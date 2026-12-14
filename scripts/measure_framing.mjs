import { chromium } from 'playwright'; import http from 'http'; import fs from 'fs'; import path from 'path';
const proj = process.argv[2]; const root = path.resolve(proj, 'web');
const types = { '.js': 'text/javascript', '.html': 'text/html', '.json': 'application/json', '.ttf': 'font/ttf' };
const srv = http.createServer((q, s) => { const p = path.join(root, decodeURIComponent(q.url.split('?')[0])); if (!p.startsWith(root) || !fs.existsSync(p)) { s.writeHead(404); return s.end(); } s.writeHead(200, { 'Content-Type': types[path.extname(p)] || 'application/octet-stream' }); fs.createReadStream(p).pipe(s); }).listen(0);
await new Promise(r => srv.on('listening', r));
const br = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--disable-gpu-sandbox'] });
const pg = await br.newPage({ viewport: { width: 1080, height: 1920 } });
await pg.goto(`http://localhost:${srv.address().port}/index.html`);
await pg.waitForFunction(() => window.READY || window.ERR, null, { timeout: 120000 });
const err = await pg.evaluate(() => window.ERR); if (err) { console.log('story error:', err); process.exit(1); }
const shots = await pg.evaluate(() => window.SHOTLIST);
const out = [];
for (const [a, b] of shots) {
  const ts = [0.15, 0.35, 0.55, 0.75, 0.9].map(f => a + (b - a) * f);
  for (const t of ts) {
    const box = await pg.evaluate(t => { window.seek(t); return window.BBOX ? window.BBOX() : null; }, t);
    out.push({ shot: shots.indexOf(shots.find(s => s[0] === a)) + 1, t: +t.toFixed(2), box });
  }
}
console.log(JSON.stringify({ shots, samples: out }));
await br.close(); srv.close();
