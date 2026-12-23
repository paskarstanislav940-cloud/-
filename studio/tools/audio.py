"""Original score + soft effects, ducked under the voice. Synthesised here, so nothing to license."""
import sys, json, subprocess, numpy as np, soundfile as sf
ep = sys.argv[1]; tm = json.load(open(f"{ep}/build/timing.json")); v, sr = sf.read(f"{ep}/build/voice.wav"); n = len(v)
rng = np.random.default_rng(1); m = np.zeros((n, 2)); hz = lambda k: 440*2**((k-69)/12)
def add(sig, t, pan=0.0, g=1.0):
    i = int(t*sr); s = sig[:max(0, n-i)]
    if i >= 0 and len(s): m[i:i+len(s), 0] += s*g*(1-pan); m[i:i+len(s), 1] += s*g*(1+pan)
beat = 60/88; bar = 4*beat
prog = [[45,57,60,64,67],[41,53,57,60,64],[48,55,60,64,67],[43,55,59,62,69]]
tt = np.arange(int((bar+1.6)*sr))/sr
env = np.minimum(1, tt/1.1)*np.clip((bar+1.6-tt)/1.6, 0, 1)
pads = []
for ch in prog:
    p = sum((np.sin(2*np.pi*hz(k)*tt)+.35*np.sin(2*np.pi*hz(k)*1.003*tt)+.12*np.sin(4*np.pi*hz(k)*tt))/(1+.25*i) for i, k in enumerate(ch)); pads.append(p*env*.05)
pt = np.arange(int(.9*sr))/sr
pl = {k: (np.sin(2*np.pi*hz(k)*pt)+.3*np.sin(6*np.pi*hz(k)*pt)*np.exp(-pt*14))*np.exp(-pt*6.5)*np.minimum(1, pt/.004) for ch in prog for k in [x+12 for x in ch[1:]]}
st = [0]+[l["t0"]-.4 for a, l in zip(tm["lines"], tm["lines"][1:]) if a["scene"] != l["scene"]]
quiet = {"why", "long"}; sc = [tm["lines"][0]["scene"]]+[l["scene"] for a, l in zip(tm["lines"], tm["lines"][1:]) if a["scene"] != l["scene"]]
b = 0
while b*bar < n/sr:
    t = b*bar; ch = prog[b//2 % 4]; add(pads[b//2 % 4], t)
    s = sc[max(i for i, x in enumerate(st) if x <= t)]
    if s not in quiet:
        for q, k in enumerate([1,3,2,4,3,2,4,3]):
            if rng.random() < .8: add(pl[ch[k]+12], t+q*beat/2, .35*(-1)**q, .05*(1.2 if q == 0 else .8))
    b += 1
w = np.arange(int(.55*sr))/sr; nz = np.convolve(rng.standard_normal(len(w)), np.ones(14)/14, "same")*np.sin(np.pi*w/.55)**2
for x in st[1:]: add(nz, x-.05, 0, .16)
d = np.arange(int(1.1*sr))/sr; thud = np.sin(2*np.pi*(46*d+9*(1-np.exp(-d*18))))*np.exp(-d*4.2)
L = {l["id"]: l for l in tm["lines"]}; cues = json.load(open(f"{ep}/cues.json"))
for i, k, off in cues: add(thud, L[i]["sents"][k]["t0"]+off, 0, .30)
e = np.convolve(np.abs(v), np.ones(int(.25*sr))/int(.25*sr), "same"); duck = 1-.5*np.clip(e/.03, 0, 1)
f = np.minimum(1, np.minimum(np.arange(n)/sr/1.5, (n-np.arange(n))/sr/3))
mix = v[:, None]*.9+m*(duck*f)[:, None]*.27
sf.write(f"{ep}/build/mix.wav", mix/max(1, np.abs(mix).max()/.97), sr, subtype="PCM_24")
rms = lambda x: 20*np.log10(np.sqrt((x**2).mean())+1e-9); sp = e > .03
print("voice dB", rms(v[sp]), "music under voice dB", rms((m*(duck*f)[:, None]*.27)[sp]))
