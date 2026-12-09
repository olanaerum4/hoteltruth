// Serves klipp/promo over http (ES modules + three.js), then captures video.html frame by frame.
// node render.js --preview 1,5,10   -> out/preview_*.png
// node render.js                    -> out/video_silent.mp4
const { chromium } = require('playwright');
const { spawn } = require('child_process');
const http = require('http'); const fs = require('fs'); const path = require('path');
const ROOT = path.join(__dirname, '..');
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.jpg': 'image/jpeg', '.png': 'image/png', '.woff2': 'font/woff2' };
const srv = http.createServer((req, res) => {
  const f = path.join(ROOT, decodeURIComponent(req.url.split('?')[0]));
  if (!f.startsWith(ROOT) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { 'Content-Type': TYPES[path.extname(f)] || 'application/octet-stream' }); fs.createReadStream(f).pipe(res);
});
const TL = JSON.parse(fs.readFileSync(path.join(__dirname, 'timeline.json')));
const FPS = 30;
(async () => {
  await new Promise((r) => srv.listen(0, r));
  fs.mkdirSync(path.join(__dirname, 'out'), { recursive: true });
  const b = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const p = await b.newPage({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: 1 });
  p.on('console', (m) => ['error', 'warning'].includes(m.type()) && console.log('console:', m.text()));
  p.on('pageerror', (e) => console.log('pageerror:', e.message));
  await p.goto(`http://localhost:${srv.address().port}/${path.basename(__dirname)}/video.html`);
  await p.waitForFunction(() => window.ready === true, null, { timeout: 60000 });
  await p.evaluate(async (tl) => { await document.fonts.ready; await window.setup(tl); }, TL);
  const pi = process.argv.indexOf('--preview');
  if (pi > 0) {
    for (const t of process.argv[pi + 1].split(',').map(Number)) {
      await p.evaluate((t) => window.render(t), t);
      await p.screenshot({ path: path.join(__dirname, `out/preview_${t.toFixed(2)}.png`) });
    }
  } else {
    const n = Math.ceil(TL.total * FPS);
    const ff = spawn('ffmpeg', ['-v', 'error', '-y', '-f', 'image2pipe', '-framerate', String(FPS), '-i', '-', '-c:v', 'libx264', '-preset', 'medium',
      '-crf', '17', '-pix_fmt', 'yuv420p', path.join(__dirname, 'out/video_silent.mp4')], { stdio: ['pipe', 'inherit', 'inherit'] });
    for (let i = 0; i < n; i++) {
      await p.evaluate((t) => window.render(t), i / FPS);
      const buf = await p.screenshot({ type: 'jpeg', quality: 93 });
      if (!ff.stdin.write(buf)) await new Promise((r) => ff.stdin.once('drain', r));
      if (i % 90 === 0) console.log(`frame ${i}/${n}`);
    }
    ff.stdin.end(); await new Promise((r) => ff.on('close', r));
  }
  await b.close(); srv.close(); console.log('done');
})();
