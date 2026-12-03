// Vercel serverless function for the daily leaderboard on døgn.no.
// Needs an Upstash Redis database: set UPSTASH_REDIS_REST_URL and UPSTASH_REDIS_REST_TOKEN in Vercel.
// GET  /api/toppliste?dato=YYYY-MM-DD  -> [{id,nick,n,total,t}]
// POST /api/toppliste {dato,id,nick,n,total,t} -> {ok:true}   (keeps each player's best result per day)
const URL_ = process.env.UPSTASH_REDIS_REST_URL, TOKEN = process.env.UPSTASH_REDIS_REST_TOKEN;
const redis = cmd => fetch(URL_, { method: 'POST', headers: { Authorization: `Bearer ${TOKEN}`, 'Content-Type': 'application/json' }, body: JSON.stringify(cmd) }).then(r => r.json()).then(j => j.result);
const osloDate = (offset = 0) => new Date(Date.now() + offset * 864e5).toLocaleDateString('sv-SE', { timeZone: 'Europe/Oslo' });
const DATE = /^\d{4}-\d{2}-\d{2}$/;

export default async function handler(req, res) {
  res.setHeader('Cache-Control', 'no-store');
  if (!URL_ || !TOKEN) return res.status(503).json({ error: 'Toppliste er ikke satt opp' });
  if (req.method === 'GET') {
    const dato = String(req.query.dato || '');
    if (!DATE.test(dato)) return res.status(400).json({ error: 'Ugyldig dato' });
    const flat = (await redis(['HGETALL', `dogn:${dato}`])) || [];
    const out = [];
    for (let i = 0; i < flat.length; i += 2) { try { out.push({ id: flat[i], ...JSON.parse(flat[i + 1]) }); } catch {} }
    return res.status(200).json(out);
  }
  if (req.method === 'POST') {
    const b = typeof req.body === 'string' ? JSON.parse(req.body || '{}') : (req.body || {});
    const { dato, id } = b, n = Math.floor(b.n), total = Math.floor(b.total), t = Math.floor(b.t);
    const nick = String(b.nick || 'Anonym').replace(/[\u0000-\u001f<>]/g, '').trim().slice(0, 20) || 'Anonym';
    if (![osloDate(0), osloDate(-1)].includes(dato)) return res.status(400).json({ error: 'Feil dato' });
    if (!/^[a-z0-9]{8,40}$/.test(String(id))) return res.status(400).json({ error: 'Ugyldig id' });
    if (!(total > 0 && total <= 100 && n >= 0 && n <= total && t >= 1000 && t <= 864e5)) return res.status(400).json({ error: 'Ugyldig resultat' });
    const key = `dogn:${dato}`, prev = await redis(['HGET', key, id]);
    let keep = { nick, n, total, t };
    if (prev) { try { const p = JSON.parse(prev); if (p.n > n || (p.n === n && p.t <= t)) keep = { ...p, nick }; } catch {} }
    await redis(['HSET', key, id, JSON.stringify(keep)]);
    await redis(['EXPIRE', key, 60 * 864e2]);
    return res.status(200).json({ ok: true });
  }
  res.setHeader('Allow', 'GET, POST');
  return res.status(405).end();
}
