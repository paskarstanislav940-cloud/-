"""script.txt -> build/voice.wav + build/timing.json (exact start/end of every line)."""
import sys, os, re, json, hashlib
import numpy as np, soundfile as sf
from concurrent.futures import ProcessPoolExecutor
VOICE, SPEED = "am_michael", 1.0
M = os.environ.get("KOKORO_DIR", os.path.join(os.path.dirname(__file__), "..", "models"))
ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "x x twenty thirty forty fifty sixty seventy eighty ninety".split()
def words(n):
    if n < 20: return ONES[n]
    if n < 100: return TENS[n//10] + ("-"+ONES[n%10] if n%10 else "")
    if n < 1000: return ONES[n//100]+" hundred" + (" "+words(n%100) if n%100 else "")
    return words(n//1000)+" thousand" + (" "+words(n%1000) if n%1000 else "")
def say(t):
    t = re.sub(r"\$([\d,]+)", lambda m: words(int(m[1].rstrip(",").replace(",","")))+" dollars"+("," if m[1].endswith(",") else ""), t)
    t = re.sub(r"\b(20)(\d\d)\b", lambda m: "twenty "+words(int(m[2])), t)
    t = re.sub(r"(\d+)\.(\d+)", lambda m: words(int(m[1]))+" point "+words(int(m[2])), t)
    t = re.sub(r"\d+", lambda m: words(int(m[0])), t)
    return t.replace("Cotality", "Co-tality")
def split(t): return re.split(r"(?<=[.?!])\s+", t)
def synth(job):
    global K
    f = os.path.join(M, "cache", hashlib.md5(f"{VOICE}{SPEED}{say(job)}".encode()).hexdigest()+".npy")
    if os.path.exists(f): return np.load(f)
    if "K" not in globals():
        import onnxruntime as ort
        from kokoro_onnx import Kokoro
        o = ort.SessionOptions(); o.intra_op_num_threads = 1
        K = Kokoro.from_session(ort.InferenceSession(f"{M}/kokoro-v1.0.onnx", o), f"{M}/voices-v1.0.bin")
    a, sr = K.create(say(job), voice=VOICE, speed=SPEED, lang="en-us")
    i = np.where(np.abs(a) > 0.01)[0]
    a = a[max(0, i[0]-600): i[-1]+1800].astype(np.float32)
    a[-600:] *= np.linspace(1, 0, 600)
    os.makedirs(os.path.dirname(f), exist_ok=True); np.save(f, a)
    return a
if __name__ == "__main__":
    ep = sys.argv[1]; os.makedirs(f"{ep}/build", exist_ok=True)
    lines, scene = [], None
    for l in open(f"{ep}/script.txt"):
        l = l.strip()
        if l.startswith("#"): scene = l[1:].strip()
        elif "|" in l:
            i, t = l.split("|", 1); lines.append((scene, i.strip(), t.strip()))
    jobs = [s for l in lines for s in split(l[2])]
    with ProcessPoolExecutor(4) as p: clips = list(p.map(synth, jobs))
    sr, t, k, prev, out, buf = 24000, 0.5, 0, None, [], []
    pos = int(t*sr); track = np.zeros(sr*900, np.float32)
    for sc, i, txt in lines:
        if prev and sc != prev: pos += int(0.75*sr)
        prev = sc; e = dict(id=i, scene=sc, sents=[])
        for s in split(txt):
            a = clips[k]; k += 1; track[pos:pos+len(a)] += a
            e["sents"].append(dict(text=s, t0=round(pos/sr,3), t1=round((pos+len(a))/sr,3)))
            pos += len(a) + int((0.20 if len(s) < 25 else 0.28)*sr)
        e["t0"], e["t1"] = e["sents"][0]["t0"], e["sents"][-1]["t1"]; out.append(e); pos += int(0.10*sr)
    dur = pos/sr + 9.0                      # end-screen room
    track = track[:int(dur*sr)]; track *= 0.89/np.abs(track).max()
    sf.write(f"{ep}/build/voice.wav", track, sr)
    json.dump(dict(duration=round(dur,3), lines=out), open(f"{ep}/build/timing.json","w"), indent=1)
    print("duration", dur, "lines", len(out))
