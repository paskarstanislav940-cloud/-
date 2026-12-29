import torch,soundfile as sf,time,sys
from qwen_tts import Qwen3TTSModel
torch.set_num_threads(4)
T="Зима. Минус двадцать. И качели прямо шепчут: лизни меня! Спойлер: он лизнул. Но почему язык примерзает намертво? Язык тёплый и мокрый. А железо ледяное. Металл вытягивает тепло быстрее, чем кровь успевает язык согреть. Слюна замерзает за секунду и вцепляется в железо, как суперклей! Всё. Теперь ты часть площадки. А вот дерево тепло почти не проводит. Так что лавочку лизать можно. Но не надо! Прилип? Не дёргай! Полей тёплой водой, и ты свободен. Ну что, урок усвоен? А горка тоже железная?"
I="Молодой мужчина, носитель русского языка без акцента, весёлый рассказчик коротких научпоп-роликов. Говорит быстро, живо, с иронией и улыбкой в голосе, чёткая дикция, выразительные интонации, комичные акценты, короткие паузы перед шутками."
m=Qwen3TTSModel.from_pretrained('Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign',device_map='cpu',dtype=torch.bfloat16)
for s in map(int,sys.argv[1:]):
    torch.manual_seed(s);t=time.time();w,sr=m.generate_voice_design(text=T,language='Russian',instruct=I,max_new_tokens=900);sf.write(f'vo/q{s}.wav',w[0],sr);print(s,len(w[0])/sr,'took',round(time.time()-t),flush=True)
