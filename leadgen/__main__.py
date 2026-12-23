"""Командная строка: python -m leadgen run --city "Warszawa" --country PL --langs pl,en"""
from __future__ import annotations

import argparse
import logging
import sys
from dataclasses import replace

from . import geo, pipeline
from .config import DEFAULT_SOURCES, load_settings
from .context import Context
from .http import HttpClient
from .links import write_links
from .store import Store


def _list(value: str) -> list[str]:
    return [x.strip() for x in value.split(",") if x.strip()]


def _bbox(value: str) -> list[float]:
    return [float(x) for x in value.split(",")]


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--city", help="город или несколько через запятую: Warszawa,Kraków")
    common.add_argument("--country", help="код страны: PL, UA, KZ...")
    common.add_argument("--langs", type=_list, help="языки запросов через запятую: pl,en,ru,uk")
    common.add_argument("--bbox", type=_bbox, help="границы вручную: --bbox=юг,запад,север,восток")
    common.add_argument("--config", help="файл настроек (по умолчанию config.yaml, если он есть)")

    parser = argparse.ArgumentParser(prog="leadgen", description="Поиск барбершопов для продажи сайтов")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", parents=[common], help="собрать, проверить и выгрузить лиды")
    run.add_argument("--sources", type=_list, help=f"источники: {','.join(DEFAULT_SOURCES)}")
    run.add_argument("--import", dest="imports", nargs="+", default=[], metavar="ФАЙЛ",
                     help="добавить файлы csv/xlsx/json/txt/html")
    run.add_argument("--format", choices=["csv", "xlsx", "both"])
    run.add_argument("--msg-lang", dest="msg_lang", help="язык сообщений: ru, uk, pl, en")
    run.add_argument("--sender", help="ваше имя для сообщений")
    run.add_argument("--fresh", action="store_true", help="забыть собранное по этому городу и начать заново")
    commands.add_parser("links", parents=[common], help="страница с поисковыми ссылками для работы без ключей")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = vars(build_parser().parse_args(argv))
    command, config = args.pop("command"), args.pop("config")
    imports, fresh = args.pop("imports", []), args.pop("fresh", False)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    try:
        settings = load_settings(config, args)
        cities = _list(settings.city)
        if len(cities) > 1 and (settings.bbox or imports):
            raise ValueError("--bbox и --import работают только с одним городом")
        store = Store(settings.db_path, settings.monthly_limits)
        http = HttpClient(settings.user_agent)
        paths, rows = [], []
        for city in cities:
            ctx = Context(replace(settings, city=city), store, http)
            if fresh:
                store.reset(ctx.settings.job)
            ctx.geo = geo.resolve(ctx)
            if command == "links":
                paths.append(write_links(ctx))
            else:
                rows += pipeline.run_city(ctx, imports)
        if command == "run":
            job = ctx.settings.job if len(cities) == 1 else f"{settings.country.lower()}-{len(cities)}-cities"
            paths = pipeline.finish(settings, rows, job)
    except (ValueError, FileNotFoundError) as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nОстановлено. Собранное сохранено: запустите ту же команду, чтобы продолжить.", file=sys.stderr)
        return 130
    for path in paths:
        print(path)
    return 0 if paths else 1


if __name__ == "__main__":
    sys.exit(main())
