import numpy as np,json,wave,subprocess
from scipy.signal import butter,sosfilt,fftconvolve
S=__import__('os').path.dirname(__import__('os').path.abspath(__file__))+'/';SR=48000
J=json.load(open(S+'../src/vo.json'));VO=J['L'];TOT=J['total'];N=int(TOT*SR);rng=np.random.default_rng(7)
def rd(p):
    w=wave.open(p);return np.frombuffer(w.readframes(w.getnframes()),'<i2').reshape(-1,w.getnchannels()).astype(np.float32)/32768
def wr(p,x):
    w=wave.open(p,'wb');w.setnchannels(2);w.setsampwidth(2);w.setframerate(SR);w.writeframes((np.clip(x,-1,1)*32767).astype('<i2').tobytes());w.close()
def filt(x,k,f,o=2): return sosfilt(butter(o,f,k,fs=SR,output='sos'),x,axis=0)
O=S+'../out/';t=lambda d:np.arange(int(d*SR))/SR;fx=np.zeros((N+SR*3,2))
def P(x,at,g,p=0):
    i=int(at*SR);fx[i:i+len(x),0]+=x*g*(1-p);fx[i:i+len(x),1]+=x*g*(1+p)
def whoosh(d=.45):
    x=t(d);n=rng.standard_normal(len(x));out=np.zeros(len(x))
    for lo,hi,c in((300,900,.25),(900,2500,.5),(2500,7000,.75)): out+=filt(n,'bandpass',[lo,hi])*np.exp(-((x/d-c)/.2)**2)
    return out
def popx(): x=t(.09);return np.sin(2*np.pi*(420*x+2600*x*x))*np.exp(-x*38)
def bell(f=1900,r=6): x=t(.9);return sum(np.sin(2*np.pi*f*k*x)*w for k,w in((1,1),(2.01,.5),(2.98,.3)))*np.exp(-x*r)
def boom(): x=t(.9);return np.tanh(2.2*np.sin(2*np.pi*(42*x+7*(1-np.exp(-x*22))))*np.exp(-x*5))+filt(rng.standard_normal(len(x)),'lowpass',1800)*np.exp(-x*26)*.7
def clank(): x=t(1.1);return sum(np.sin(2*np.pi*f*x)*np.exp(-x*r) for f,r in((523,6),(811,7),(1277,9),(2130,12)))*.5+filt(rng.standard_normal(len(x)),'highpass',1500)*np.exp(-x*40)
def crunch():
    x=t(.6);o=np.zeros(len(x));n=filt(rng.standard_normal(len(x)),'bandpass',[400,6000])
    for k in range(9): o+=n*np.exp(-np.maximum(0,x-k*.035)*50)*(x>=k*.035)*rng.uniform(.3,1)
    return o
def beep(): x=t(.12);return np.sin(2*np.pi*1000*x)*np.minimum(1,(.12-x)*60)


A=[v['a']-.04 for v in VO]
def splat(): x=t(.25);return (np.sin(2*np.pi*(260*x-380*x*x))*.8+filt(rng.standard_normal(len(x)),'bandpass',[300,2400])*.7)*np.exp(-x*20)
def boing(): x=t(.5);return np.sin(2*np.pi*(170*x+9*np.sin(2*np.pi*11*x)*np.exp(-x*5)))*np.exp(-x*7)
def water(d): x=t(d);n=filt(rng.standard_normal(len(x)),'bandpass',[700,4200]);return n*(.6+.4*np.sin(2*np.pi*13*x))*np.minimum(1,x*12)*np.minimum(1,(d-x)*8)
def tick(): x=t(.06);return np.sin(2*np.pi*2300*x)*np.exp(-x*90)
def fan(): x=t(1.0);return sum(np.sin(2*np.pi*f*x*(1-.02*x))/(i+1) for i,f in enumerate((110,116.5,220,233)))*np.exp(-x*2.6)
nn=lambda s:''.join(c for c in s.lower().replace('ё','е') if c.isalpha())
def W(i,s): return next(w[1] for w in J['W'] if w[3]==i and nn(w[0]).startswith(nn(s)))
for a in A[1:]: P(whoosh(.24),a-.1,.1)
def step(): x=t(.12);return filt(rng.standard_normal(len(x)),'bandpass',[900,5200])*np.exp(-x*32)
def wind(d): x=t(d);return filt(rng.standard_normal(len(x)),'bandpass',[220,800])*np.hanning(len(x))
def creak(): x=t(.7);return np.sign(np.sin(2*np.pi*(95+45*np.sin(2*np.pi*1.4*x))*x))*filt(rng.standard_normal(len(x)),'lowpass',900)*np.hanning(len(x))
def coo(): x=t(.5);return np.sin(2*np.pi*(430*x+4*np.sin(2*np.pi*22*x)))*np.hanning(len(x))
def pluck(f): x=t(.3);return np.sin(2*np.pi*f*x)*np.exp(-x*14)
P(wind(A[1]),0,.12)
k=0;x0=.1
while x0<W(0,'качели')-.2: P(step(),x0,.12);x0+=.21
P(bell(2400,5),W(0,'минус'),.07);P(creak(),W(0,'качели'),.12);P(popx(),W(0,'лизни')-.05,.22);P(bell(1300,3),W(0,'лизни'),.05)
l=W(1,'лизнул');P(splat(),l+.02,.4);P(boing(),l+.1,.24);P(boom(),l+.08,.28)
q=A[2]
while q<A[3]-.2: P(boing(),q,.1);q+=.48
P(bell(900,7),A[3]+.15,.08);c2=W(3,'железо')-.12;P(crunch(),c2,.16);P(bell(2300,5),c2,.1)
q=A[4]+.1
while q<A[5]-.15: P(tick(),q,.05);q+=.16
kb=W(4,'кровь');q=kb-.2
while q<A[5]-.05: P(pluck(520+(int((q-kb)*8)%2)*90),q,.07);q+=.12
z=W(5,'замерзает')
for i in range(3): P(crunch(),z+i*.16,.2);P(bell(2300+i*350,5),z+i*.16,.08)
g=W(5,'суперклей')-.05;P(clank(),g,.26);P(boom(),g,.3)
P(wind(A[7]-A[6]),A[6],.2);P(whoosh(.45),A[6]+.55,.1);P(coo(),A[6]+1.15,.1);P(popx(),A[6]+1.05,.14)
P(splat(),A[7]+.15,.16);u=W(7,'так');P(splat(),u+.2,.16);P(splat(),u+.9,.13);P(bell(1700,6),W(7,'можно')-.05,.12);P(bell(2140,6),W(7,'можно')+.05,.1)
P(boom(),A[8],.5);P(fan(),A[8]+.02,.18)
P(bell(500,9),W(9,'не'),.1);p0=W(9,'полей')-.05;rel=W(9,'свободен')-.12
P(water(max(.5,rel-p0-.15)),p0+.2,.16);P(popx(),rel,.4);P(boing(),rel+.06,.16)
for i,f in enumerate((1046,1318,1568,2093)): P(bell(f,5),rel+.1+i*.08,.07)
P(popx(),A[10]+.15,.14)
e=J['lick'];P(splat(),e+.02,.45);P(boom(),e+.05,.5);P(crunch(),e+.12,.22);P(fan(),e+.35,.14)
# music: own bouncy pizzicato loop, 112 bpm
m=np.zeros((N+SR*3,2));b=60/112;mf=lambda n:440*2**((n-69)/12)
def plk(n,dd=.3): x=t(dd);f=mf(n);return sum(np.sin(2*np.pi*f*k*x)/k**1.5*np.exp(-x*(9+4*k)) for k in range(1,6))
def M(x,at,g,p=0):
    i=int(at*SR)
    if i<N: m[i:i+len(x),0]+=x*g*(1-p);m[i:i+len(x),1]+=x*g*(1+p)
ch=[[60,64,67],[57,60,64],[65,69,72],[67,71,74]];mel=[76,None,79,76,None,72,74,None,76,None,72,69,None,72,74,71]
for k in range(int(N/SR/(b/2))+1):
    at=k*b/2;c=ch[(k//8)%4]
    if k%2==0: M(plk(c[0]-24+(7 if k%4==2 else 0),.4),at,.30)
    else:
        for j,n in enumerate(c): M(plk(n),at,.10,(j-1)*.4)
        x=t(.04);M(filt(rng.standard_normal(len(x)),'highpass',7000)*np.exp(-x*100),at,.05,.2)
    n=mel[k%16]
    if n and (k//16)%2==0: M(plk(n,.35),at,.09,.25)
m=m[:N];g=np.ones(N)
for a0,a1,v in((A[6],A[7]-.1,0),(A[8],A[9]-.05,0),(J['lick'],TOT,0)): g[int(a0*SR):int(a1*SR)]=v
g=np.convolve(g,np.ones(1600)/1600,'same');g[-int(.5*SR):]*=np.linspace(1,0,int(.5*SR))
wr(O+'m.wav',m*g[:,None]*.75);wr(O+'fx.wav',fx[:N])
