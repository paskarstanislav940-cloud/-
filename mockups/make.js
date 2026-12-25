// node mockups/make.js ПАПКА  ->  картинки макетов
const {chromium}=require('playwright'),fs=require('fs'),path=require('path');
const out=process.argv[2]||'output/mockups';fs.mkdirSync(out,{recursive:true});
const names=['gostro','vusan','komora','chub'],bg=['#e9e9ea','#3bb3c3','#e8a598','#c8f04b'];
(async()=>{const b=await chromium.launch(),url='file://'+path.join(__dirname,'site.html');
 await Promise.all(names.map(async(n,i)=>{
  const shot=async(w,h,full,at)=>{const p=await b.newPage({viewport:{width:w,height:h},deviceScaleFactor:full?1:2});p.on('pageerror',e=>console.log(n,e.message));
   await p.goto(`${url}?d=${i+1}`,{waitUntil:'networkidle'});await p.evaluate(()=>document.fonts.ready);
   if(await p.evaluate(()=>document.documentElement.scrollWidth>innerWidth))console.log(n,w,'шире экрана');
   if(at)await p.evaluate(s=>{document.querySelector('footer').style.paddingBottom='160px';scrollTo(0,document.querySelector(s).getBoundingClientRect().top)},at);
   const r=await p.screenshot({fullPage:!!full});await p.close();return r};
  const [pc,mob,full,mob2]=await Promise.all([shot(1360,850),shot(390,800),shot(1360,850,1),shot(390,800,0,'.bk')]);
  fs.writeFileSync(`${out}/${i+1}-${n}-full.png`,full);
  const u=x=>'data:image/png;base64,'+x.toString('base64');
  const p=await b.newPage({viewport:{width:1080,height:1350},deviceScaleFactor:2});
  await p.setContent(`<style>body{margin:0;width:1080px;height:1350px;background:${bg[i]};position:relative;overflow:hidden}
   .w{position:absolute;left:60px;top:60px;width:960px;border-radius:14px;overflow:hidden;box-shadow:0 30px 60px #0005;background:#fff}.w i{display:block;height:34px;background:#f1f1f3}.w i::before{content:"";display:block;width:12px;height:12px;border-radius:9px;background:#c5c7cc;box-shadow:20px 0 #c5c7cc,40px 0 #c5c7cc;position:absolute;left:16px;top:11px}img{display:block;width:100%}
   .m{position:absolute;left:190px;top:640px;width:310px;border:10px solid #111;border-radius:42px;overflow:hidden;box-shadow:0 30px 60px #0007}.n{left:580px}</style><div class="w"><i></i><img src="${u(pc)}"></div><div class="m"><img src="${u(mob)}"></div><div class="m n"><img src="${u(mob2)}"></div>`);
  await p.waitForTimeout(200);await p.screenshot({path:`${out}/${i+1}-${n}.jpg`,quality:90,type:'jpeg'});await p.close();
 }));await b.close()})();
