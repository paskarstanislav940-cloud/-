"""Transcribe the narration and list lines whose words differ from the script."""
import sys, json, re, difflib, glob, os
import numpy as np, soundfile as sf
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.dirname(__file__))
from tts import say
D = os.environ["ASR_DIR"]
def norm(s): return re.sub(r"[^a-z0-9 ]", "", s.lower().replace("-", " ")).split()
def run(a):
    global R
    if "R" not in globals():
        import sherpa_onnx
        R = sherpa_onnx.OfflineRecognizer.from_whisper(encoder=f"{D}/base.en-encoder.int8.onnx", decoder=f"{D}/base.en-decoder.int8.onnx", tokens=f"{D}/base.en-tokens.txt", num_threads=1)
    s = R.create_stream(); s.accept_waveform(16000, a); R.decode_stream(s); return s.result.text.strip()
if __name__ == "__main__":
    ep = sys.argv[1]; L = json.load(open(f"{ep}/build/timing.json"))["lines"]; w, sr = sf.read(f"{ep}/build/voice.wav", dtype="float32")
    cl = []
    for l in L:
        a = w[int((l["t0"]-.1)*sr):int((l["t1"]+.15)*sr)]
        cl.append(np.interp(np.arange(0, len(a), 1.5), np.arange(len(a)), a).astype("float32"))
    with ProcessPoolExecutor(4) as p: T = list(p.map(run, cl))
    for l, t in zip(L, T):
        src = " ".join(s["text"] for s in l["sents"]); h = re.sub(r"(?<=\d),(?=\d)", "", t)
        h = re.sub(r"\b19|(?!x)x", lambda m: m[0], h)
        a, b = norm(say(src)), norm(say(h))
        r = difflib.SequenceMatcher(None, a, b).ratio()
        if r < .93: print(f"{r:.2f} {l['id']}\n   SRC {src}\n   ASR {t}")
