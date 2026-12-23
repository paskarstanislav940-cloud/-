import sys, json, re
ep = sys.argv[1]; tm = json.load(open(f"{ep}/build/timing.json")); f = lambda t: "%02d:%02d:%02d,%03d" % (t//3600, t//60%60, t%60, round(t%1*1000)%1000); out = []
for l in tm["lines"]:
    for s in l["sents"]:
        w, parts = s["text"].split(), [[]]
        for x in w:
            if len(" ".join(parts[-1]+[x])) > 74: parts.append([])
            parts[-1].append(x)
        if len(parts) > 1 and len(parts[-1]) < 3: parts[-1].insert(0, parts[-2].pop()); parts[-1].insert(0, parts[-2].pop())
        tot = sum(len(" ".join(p)) for p in parts); t = s["t0"]
        for p in parts:
            d = (s["t1"]-s["t0"])*len(" ".join(p))/tot; out.append((t, t+d, " ".join(p))); t += d
open(sys.argv[2], "w").write("".join(f"{i}\n{f(a)} --> {f(b)}\n{t}\n\n" for i, (a, b, t) in enumerate(out, 1)))
seen = []
for l in tm["lines"]:
    if l["scene"] not in seen: seen.append(l["scene"]); t = max(0, l["t0"]-.4) if len(seen) > 1 else 0; print("%d:%02d" % (t//60, t%60), l["scene"])
