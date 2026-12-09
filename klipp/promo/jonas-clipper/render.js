// node render.js --preview t1,t2,...   -> out/preview_*.png + contact sheet
// node render.js                       -> out/video_silent.mp4 (30 fps, 1080x1920)
const { chromium } = require('playwright');
const { spawn } = require('child_process');
const fs = require('fs'); const path = require('path');
const TL = JSON.parse(fs.readFileSync(path.join(__dirname, 'timeline.json')));
const FPS = 30;
(async () => {
  fs.mkdirSync(path.join(__dirname, 'out'), { recursive: true });
  const b = await chromium.launch({ args: ['--allow-file-access-from-files'] });
  const p = await b.newPage({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: 1 });
  p.on('console', (m) => m.type() === 'error' && console.log('console:', m.text()));
  p.on('pageerror', (e) => console.log('pageerror:', e.message));
  await p.goto('file://' + path.join(__dirname, 'video.html'));
  await p.evaluate(async (tl) => { await document.fonts.ready; window.setup(tl); }, TL);
  const pi = process.argv.indexOf('--preview');
  if (pi > 0) {
    const ts = process.argv[pi + 1].split(',').map(Number);
    for (const t of ts) {
      await p.evaluate((t) => window.render(t), t);
      await p.screenshot({ path: path.join(__dirname, `out/preview_${t.toFixed(2)}.png`) });
    }
    await b.close(); return;
  }
  const n = Math.ceil(TL.total * FPS);
  const ff = spawn('ffmpeg', ['-v', 'error', '-y', '-f', 'image2pipe', '-framerate', String(FPS), '-i', '-',
    '-c:v', 'libx264', '-preset', 'medium', '-crf', '17', '-pix_fmt', 'yuv420p', path.join(__dirname, 'out/video_silent.mp4')], { stdio: ['pipe', 'inherit', 'inherit'] });
  for (let i = 0; i < n; i++) {
    await p.evaluate((t) => window.render(t), i / FPS);
    const buf = await p.screenshot({ type: 'jpeg', quality: 93 });
    if (!ff.stdin.write(buf)) await new Promise((r) => ff.stdin.once('drain', r));
    if (i % 150 === 0) console.log(`frame ${i}/${n}`);
  }
  ff.stdin.end(); await new Promise((r) => ff.on('close', r));
  await b.close(); console.log('done');
})();
