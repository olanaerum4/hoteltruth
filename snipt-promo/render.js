const { chromium } = require('playwright');
const path=require('path');
(async()=>{
  const [,,mode,out]=process.argv;
  const b=await chromium.launch();
  const p=await b.newPage({viewport:{width:1920,height:1080},deviceScaleFactor:1});
  p.on('pageerror',e=>console.log('ERR',e.message));
  await p.goto('file://'+path.resolve('promo.html'));
  await p.evaluate(()=>document.fonts.ready);
  await p.evaluate(()=>window.videosReady());
  const times= mode==='check' ? [1.5,4,6.4,9.6,11.5,15.6,20.5,22.6,25] : Array.from({length:26*30},(_, i)=>i/30);
  let i=0;
  for(const t of times){
    await p.evaluate(t=>window.render(t),t);
    await p.evaluate(t=>window.syncVideos(t),t);
    await p.screenshot({path:`${out}/${String(i).padStart(4,'0')}.${mode==='check'?'png':'jpg'}`, ...(mode==='check'?{}:{type:'jpeg',quality:92})});
    i++;
  }
  await b.close();
})();
