import {bundle} from '@remotion/bundler';import {selectComposition,renderMedia,renderStill,openBrowser} from '@remotion/renderer';
const B='/opt/pw-browsers/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell';
const serveUrl=await bundle({entryPoint:process.cwd()+'/src/index.tsx'});const br=await openBrowser('chrome',{browserExecutable:B});const o={serveUrl,puppeteerInstance:br,browserExecutable:B};const composition=await selectComposition({...o,id:'T'});
if(process.argv[2]==='still')await Promise.all(process.argv.slice(3).map(Number).map(t=>renderStill({...o,composition,frame:Math.round(t*30),output:`out/s_${String(t.toFixed(2)).padStart(5,'0')}.png`,scale:.3,imageFormat:'png'})));
else await renderMedia({...o,composition,codec:'h264',crf:17,imageFormat:'jpeg',jpegQuality:92,outputLocation:'out/v.mp4',concurrency:4,muted:true});
console.log('frames',composition.durationInFrames);await br.close({silent:true});process.exit(0);
