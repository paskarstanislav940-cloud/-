"""Escrow model for episode 001. Every example number in the video comes from here.
Rules modelled: annual analysis, cushion <= 1/6 of yearly bills, shortage spread over 12 months."""
import json, os

LOAN, RATE, N = 320_000, 0.065, 360
r = RATE / 12
PI = LOAN * r / (1 - (1 + r) ** -N)
INS_M, TAX_M = 4, 10          # month the insurer / the county is paid

def start_target(ins, tax):
    """Smallest opening balance that never drops below the cushion."""
    dep, cushion = (ins + tax) / 12, (ins + tax) / 6
    bal, low = 0, 0
    for m in range(1, 13):
        bal += dep - (ins if m == INS_M else 0) - (tax if m == TAX_M else 0)
        low = min(low, bal)
    return cushion - low

def run(start, dep, ins, tax):
    out, bal = [start], start
    for m in range(1, 13):
        bal += dep - (ins if m == INS_M else 0) - (tax if m == TAX_M else 0)
        out.append(round(bal, 2))
    return out

old, new, third = (1800, 3600), (2400, 4200), (3000, 4800)
s1 = start_target(*old)
d1, d2, d3 = (sum(x) / 12 for x in (old, new, third))
plan, real = run(s1, d1, *old), run(s1, d1, *new)
s2 = start_target(*new)
short = s2 - real[-1]
base = PI + d1
p2 = PI + d2 + short / 12
flat_end = run(real[-1], d2 + short / 12, *new)[-1]
rise_end = run(real[-1], d2 + short / 12, *third)[-1]
short3 = start_target(*third) - rise_end
esc = [d1 * 1.06 ** y for y in range(30)]
R = dict(PI=PI, escrow1=d1, pay1=base, cushion1=sum(old)/6, cushion2=sum(new)/6, plan=plan, real=real,
  start1=s1, start2=s2, shortage=short, layer1=d2-d1, layer2=(sum(new)-sum(old))/12, layer3=(s2-s1)/12,
  increase=p2-base, pay2=p2, extra_year=(p2-base)*12,
  A_next=PI+d2, A_short=start_target(*new)-flat_end, B_next=PI+d3+short3/12, B_short=short3, C=PI+d2,
  newbuild=(4800-900)/12, escrow30=esc, cross_year=next(i+1 for i,e in enumerate(esc) if e>PI),
  last=PI+esc[-1])
if __name__ == "__main__":
    R = json.loads(json.dumps(R), parse_float=lambda x: round(float(x), 2))
    json.dump(R, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "model.json"), "w"), indent=1)
    for k, v in R.items(): print(k, v)
