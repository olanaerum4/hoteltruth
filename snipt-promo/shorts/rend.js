const { chromium } = require('playwright');
(async()=>{
  const [,,page,dur,out,checks]=process.argv;
  const b=await chromium.launch();
  const p=await b.newPage({viewport:{width:1920,height:1080},deviceScaleFactor:1});
  p.on('pageerror',e=>console.log('ERR',e.message)); p.on('console',m=>{if(m.type()==='error')console.log('CONSOLE',m.text())});
  await p.goto(`http://localhost:8765/${page}.html`);
  await p.evaluate(()=>window.ready);
  await p.evaluate(()=>window.K.videosReady());
  const times= checks ? checks.split(',').map(Number) : Array.from({length:Math.round(+dur*30)},(_, i)=>i/30);
  let i=0;
  for(const t of times){
    await p.evaluate(t=>window.render(t),t);
    await p.evaluate(()=>window.K.sync());
    await p.screenshot({path:`${out}/${String(i).padStart(4,'0')}.${checks?'png':'jpg'}`, ...(checks?{}:{type:'jpeg',quality:92})});
    i++;
  }
  await b.close();
})();
