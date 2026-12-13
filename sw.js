/* Lezioni animate – funzionamento offline.
   - pagina ed elenco: prima la rete (per avere le novità), se manca usa la copia salvata;
   - lezioni e audio hanno l'indirizzo con la versione (?v=...): una volta salvati si usano dalla copia;
   - quando la pagina lo chiede ("sync") scarica tutte le lezioni e i loro audio e cancella le versioni vecchie. */
const VER = 'lezioni-v1';   // pagina aggiornata subito anche nell'app installata (rev. 2)
const CAR = ['baloo-2-latin-600-normal', 'baloo-2-latin-700-normal', 'baloo-2-latin-800-normal',
  'atkinson-hyperlegible-latin-400-normal', 'atkinson-hyperlegible-latin-400-italic', 'atkinson-hyperlegible-latin-700-normal']
  .map(f => 'caratteri/' + f + '.woff2?v=1');   // caratteri salvati nell'app: stesso aspetto anche senza internet
const BASE = ['./', 'index.html', 'manifest.webmanifest', 'icona-180.png', 'icona-512.png', ...CAR];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(VER).then(c => c.addAll(BASE)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== VER).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});

async function reteSalva(req, chiave) {
  const c = await caches.open(VER);
  try {
    const r = await fetch(typeof req === 'string' ? req : req.url, { cache: 'no-store' });   // sempre la versione nuova, senza cache del browser
    if (r.ok) c.put(chiave || req, r.clone());
    return r;
  } catch (e) {
    const v = await c.match(chiave || req, { ignoreSearch: !chiave });
    if (v) return v;
    throw e;
  }
}

async function copiaPoiRete(req) {
  const c = await caches.open(VER);
  const v = await c.match(req.url);
  if (v) return v;
  const r = await fetch(req.url);
  if (r.ok || r.type === 'opaque') c.put(req.url, r.clone());
  return r;
}

// Safari chiede gli audio "a pezzi" (Range): rispondiamo con il pezzo giusto dalla copia salvata
async function audio(req) {
  const r = await copiaPoiRete(req);
  const range = req.headers.get('range');
  if (!range || !r.ok) return r;
  const buf = await r.arrayBuffer(), tot = buf.byteLength;
  const m = /bytes=(\d*)-(\d*)/.exec(range) || [];
  const da = m[1] ? +m[1] : 0, a = m[2] ? Math.min(+m[2], tot - 1) : tot - 1;
  return new Response(buf.slice(da, a + 1), {
    status: 206,
    headers: { 'Content-Type': 'audio/mpeg', 'Content-Range': `bytes ${da}-${a}/${tot}`, 'Content-Length': String(a - da + 1), 'Accept-Ranges': 'bytes' }
  });
}

self.addEventListener('fetch', e => {
  const req = e.request, u = new URL(req.url);
  if (req.method !== 'GET') return;
  if (/fonts\.(googleapis|gstatic)\.com$/.test(u.hostname)) { e.respondWith(copiaPoiRete(req)); return; }
  if (u.origin !== location.origin) return;
  if (req.mode === 'navigate') { e.respondWith(reteSalva(req, new URL('index.html', self.registration.scope).href)); return; }
  if (u.pathname.endsWith('/elenco.json')) { e.respondWith(reteSalva(u.origin + u.pathname, u.origin + u.pathname)); return; }
  if (u.pathname.endsWith('.mp3')) { e.respondWith(audio(req)); return; }
  if (u.search.includes('v=')) { e.respondWith(copiaPoiRete(req)); return; }
  e.respondWith(reteSalva(req));
});

function chiavi(L) {
  const k = [];
  L.scene.forEach((s, n) => { if (s.q) k.push('s' + n, 's' + n + 'ok', 's' + n + 'no'); else k.push('s' + n); });
  L.quiz.forEach((q, n) => k.push('q' + n, 'q' + n + 'g', 'q' + n + 's'));
  Object.keys(L.glossario || {}).forEach((_, n) => k.push('g' + n));   // spiegazioni delle parole difficili
  return k;
}

async function avvisa(msg) {
  (await self.clients.matchAll()).forEach(c => c.postMessage(msg));
}

let inCorso = null;
async function sync(elenco, comuni) {
  const c = await caches.open(VER), scope = self.registration.scope;
  const voluti = new Set(), lista = [];
  // copia dell'elenco (alla prima visita la pagina lo ha scaricato prima che il service worker fosse attivo)
  await c.put(new URL('elenco.json', scope).href, new Response(JSON.stringify({ lezioni: elenco }), { headers: { 'Content-Type': 'application/json' } }));
  for (const m of elenco) {
    const uj = new URL(m.file + '?v=' + m.v, scope).href;
    voluti.add(uj);
    let L;
    try {
      let r = await c.match(uj);
      if (!r) { r = await fetch(uj); if (!r.ok) continue; await c.put(uj, r.clone()); }
      L = await r.json();
    } catch (e) { continue; }
    if (!L.audio) continue;
    for (const k of chiavi(L)) {
      const ua = new URL(L.audio + k + '.mp3' + (m.av ? '?v=' + m.av : ''), scope).href;
      voluti.add(ua); lista.push(ua);
    }
  }
  for (const u of (comuni || [])) { voluti.add(u); lista.push(u); }
  let fatti = 0, errori = 0;
  const mancanti = [];
  for (const u of lista) { if (await c.match(u)) fatti++; else mancanti.push(u); }
  avvisa({ tipo: 'offline', fatti, tot: lista.length });
  const lavora = async () => {
    while (mancanti.length) {
      const u = mancanti.shift();
      try { const r = await fetch(u); if (r.ok) { await c.put(u, r); fatti++; } else errori++; } catch (e) { errori++; }
      avvisa({ tipo: 'offline', fatti, tot: lista.length });
    }
  };
  await Promise.all([lavora(), lavora(), lavora(), lavora()]);
  // via le versioni vecchie di lezioni e audio
  for (const req of await c.keys()) {
    const p = new URL(req.url).pathname;
    if ((/\/lezione-[^/]*\.json$/.test(p) || p.endsWith('.mp3')) && !voluti.has(req.url)) await c.delete(req);
  }
  avvisa({ tipo: 'offline', fatti, tot: lista.length, finito: true, errori });
}

self.addEventListener('message', e => {
  if (e.data && e.data.tipo === 'sync') {
    const lavoro = (inCorso || Promise.resolve()).then(() => sync(e.data.elenco, e.data.comuni)).catch(() => {});
    inCorso = lavoro;
    e.waitUntil(lavoro);
  }
});
