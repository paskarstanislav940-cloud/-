"""Очередь задач в памяти: импорт и рендер идут в двух независимых потоках."""
from __future__ import annotations

import itertools
import subprocess
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Iterable


class Cancelled(Exception):
    pass


class Job:
    _ids = itertools.count(1)

    def __init__(self, kind: str, title: str):
        self.id = next(self._ids)
        self.kind = kind
        self.title = title
        self.status = "queued"  # queued | running | done | error | cancelled
        self.progress = 0.0
        self.stage = ""
        self.error = ""
        self.result: str | None = None
        self.key: str | None = None
        self.created = time.time()
        self.started = 0.0
        self.finished = 0.0
        self.lines: deque[str] = deque(maxlen=3000)
        self.line_count = 0
        self._cancel = threading.Event()
        self._proc: subprocess.Popen | None = None
        self._lock = threading.Lock()

    def log(self, line: str) -> None:
        line = line.rstrip()
        if line:
            with self._lock:
                self.lines.append(line)
                self.line_count += 1

    def read_log(self, after: int) -> tuple[list[str], int]:
        with self._lock:
            first = self.line_count - len(self.lines)
            return list(self.lines)[max(0, after - first):], self.line_count

    def cancel(self) -> None:
        self._cancel.set()
        with self._lock:
            if self._proc and self._proc.poll() is None:
                self._proc.kill()
        if self.status == "queued":
            self.status = "cancelled"

    def check(self) -> None:
        if self._cancel.is_set():
            raise Cancelled

    def run(
        self,
        cmd: list[str],
        on_stdout: Callable[[str], None] | None = None,
        feed: Iterable | None = None,
    ) -> None:
        """Запускает процесс: stderr в лог, stdout в on_stdout, feed — кадры в stdin."""
        self.check()
        self.log("$ " + subprocess.list2cmdline(cmd))
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE if feed is not None else subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        with self._lock:
            self._proc = proc
        if self._cancel.is_set():
            proc.kill()

        def pump(stream, sink):
            # читаем байтами: ffmpeg печатает метаданные в любой кодировке
            for raw in stream:
                sink(raw.decode("utf-8", "replace"))

        readers = [
            threading.Thread(target=pump, args=(proc.stderr, self.log), daemon=True),
            threading.Thread(target=pump, args=(proc.stdout, on_stdout or self.log), daemon=True),
        ]
        for r in readers:
            r.start()
        try:
            if feed is not None:
                try:
                    for chunk in feed:
                        if self._cancel.is_set():
                            break
                        proc.stdin.write(chunk)
                except OSError:
                    pass  # процесс закрыл вход; причина будет в коде возврата и логе
                finally:
                    try:
                        proc.stdin.close()
                    except OSError:
                        pass
            code = proc.wait()
        except BaseException:
            proc.kill()
            proc.wait()
            raise
        finally:
            for r in readers:
                r.join(timeout=5)
            proc.stdout.close()
            proc.stderr.close()
            with self._lock:
                self._proc = None
        self.check()
        if code != 0:
            tail = "\n".join(list(self.lines)[-4:])
            raise RuntimeError(f"процесс завершился с кодом {code}\n{tail}")

    def public(self) -> dict:
        end = self.finished or time.time()
        return {
            "id": self.id, "kind": self.kind, "title": self.title, "status": self.status,
            "progress": round(self.progress, 4), "stage": self.stage, "error": self.error,
            "result": self.result, "key": self.key,
            "elapsed": round(end - self.started, 1) if self.started else 0,
        }


class Queue:
    def __init__(self) -> None:
        self.jobs: dict[int, Job] = {}
        self._pools = {
            "import": ThreadPoolExecutor(1, "import"),
            "render": ThreadPoolExecutor(1, "render"),
        }

    def add(self, pool: str, job: Job, work: Callable[[Job], str | None]) -> Job:
        self.jobs[job.id] = job
        self._pools[pool].submit(self._work, job, work)
        return job

    @staticmethod
    def _work(job: Job, work: Callable[[Job], str | None]) -> None:
        if job.status == "cancelled":
            return
        job.status, job.started = "running", time.time()
        try:
            job.check()
            job.result = work(job)
            job.progress, job.status = 1.0, "done"
        except Cancelled:
            job.status = "cancelled"
            job.log("Отменено")
        except Exception as e:  # граница потока: ошибка должна попасть в интерфейс
            job.status, job.error = "error", str(e) or type(e).__name__
            job.log(f"ОШИБКА: {job.error}")
        finally:
            job.finished = time.time()

    def active(self, key: str) -> Job | None:
        return next((j for j in self.jobs.values()
                     if j.key == key and j.status in ("queued", "running")), None)

    def remove(self, job_id: int) -> None:
        job = self.jobs[job_id]
        if job.status in ("queued", "running"):
            job.cancel()
        else:
            del self.jobs[job_id]

    def stop(self) -> None:
        for job in list(self.jobs.values()):
            if job.status in ("queued", "running"):
                job.cancel()
        for pool in self._pools.values():
            pool.shutdown(wait=False, cancel_futures=True)


queue = Queue()
