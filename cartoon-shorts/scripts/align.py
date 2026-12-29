
import json,re,sys,difflib,wave
from faster_whisper import WhisperModel
import os;S=os.environ.get('HF_HOME','hf')+'/'
L=["Зима. Минус двадцать. И качели прямо шепчут: лизни меня!","Спойлер: он лизнул.","Но почему язык примерзает намертво?","Язык тёплый и мокрый. А железо ледяное.","Металл вытягивает тепло быстрее, чем кровь успевает язык согреть.","Слюна замерзает за секунду и вцепляется в железо, как суперклей!","Всё. Теперь ты часть площадки.","А вот дерево тепло почти не проводит. Так что лавочку лизать можно.","Но не надо!","Прилип? Не дёргай! Полей тёплой водой, и ты свободен.","Ну что, урок усвоен?","А горка тоже железная?"]
n=lambda s:re.sub(r'[^а-я0-9]','',s.lower().replace('ё','е'))
T=[(w,i) for i,l in enumerate(L) for w in l.split()];tn=[n(w) for w,_ in T]
import glob
m=WhisperModel(glob.glob(S+'hub/models--mobiuslabsgmbh*/snapshots/*')[0],device='cpu',compute_type='int8',cpu_threads=4)
for f in sys.argv[1:]:
    seg,_=m.transcribe(f,language='ru',word_timestamps=True,beam_size=5,condition_on_previous_text=False)
    W=[(n(w.word),w.start,w.end) for s in seg for w in s.words if n(w.word)]
    a=difflib.SequenceMatcher(None,tn,[w[0] for w in W],autojunk=False);tm=[None]*len(T)
    for i,j,k in a.get_matching_blocks():
        for q in range(k): tm[i+q]=W[j+q][1:]
    miss=[T[i][0] for i in range(len(T)) if tm[i] is None]
    print(f,'match',round(a.ratio(),3),'miss',miss,'| heard:',' '.join(w[0] for w in W))
    dur=wave.open(f).getnframes()/wave.open(f).getframerate();i=0
    while i<len(T):
        if tm[i] is None:
            j=i
            while j<len(T) and tm[j] is None:j+=1
            p=tm[i-1][1] if i else 0;q=tm[j][0] if j<len(T) else dur
            for k in range(i,j):tm[k]=(p+(q-p)*(k-i)/(j-i),p+(q-p)*(k-i+1)/(j-i))
            i=j
        else:i+=1
    ls=[{'s':l,'a':min(tm[k][0] for k in range(len(T)) if T[k][1]==i),'b':max(tm[k][1] for k in range(len(T)) if T[k][1]==i)} for i,l in enumerate(L)]
    ls[0]['a']=0
    json.dump({'L':ls,'W':[[re.sub(r'[.,:]','',w),round(tm[k][0],3),round(tm[k][1],3),i] for k,(w,i) in enumerate(T)],'lick':ls[11]['b']+.3,'total':ls[11]['b']+2.0},open(f[:-4]+'.json','w'),ensure_ascii=False)
