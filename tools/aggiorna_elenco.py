#!/usr/bin/env python3
"""Rigenera elenco.json dalle lezioni lezione-*.json nella radice del repo.
Uso: python3 tools/aggiorna_elenco.py   (dalla radice del repo)
Controlla anche che ogni lezione sia valida e che gli audio esistano."""
import glob, hashlib, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
elenco, errori = [], []

for f in sorted(glob.glob('lezione-*.json')):
    raw = open(f, 'rb').read()
    try:
        L = json.loads(raw)
    except Exception as e:
        errori.append(f'{f}: JSON non valido ({e})'); continue
    for k in ('id', 'liv', 'classe', 'materia', 'titolo', 'scene', 'quiz'):
        if k not in L: errori.append(f'{f}: manca il campo "{k}"')
    if any(e.startswith(f) for e in errori): continue
    def domanda(q, dove):
        t = q.get('t', 'scelta')
        if not q.get('q') or not q.get('s'): errori.append(f'{f}: {dove} senza domanda o spiegazione')
        if t in ('scelta', 'completa'):
            if not (0 <= q.get('ok', -1) < len(q.get('o', []))): errori.append(f'{f}: {dove} "ok" fuori range')
            if t == 'completa' and '___' not in q.get('q', ''): errori.append(f'{f}: {dove} "completa" senza ___')
        elif t == 'vf':
            if not isinstance(q.get('v'), bool): errori.append(f'{f}: {dove} "vf" senza v true/false')
        elif t == 'ordina':
            if len(q.get('o', [])) < 3: errori.append(f'{f}: {dove} "ordina" con meno di 3 voci')
        elif t == 'abbina':
            c = q.get('coppie', [])
            if len(c) < 2 or any(len(x) != 2 for x in c) or len({x[1] for x in c}) != len(c):
                errori.append(f'{f}: {dove} "abbina": servono almeno 2 coppie con le voci di destra tutte diverse')
        else: errori.append(f'{f}: {dove} tipo "{t}" sconosciuto')
    for n, s in enumerate(L['scene']):
        if s.get('q') is not None: domanda(s, f'scena {n}')
        elif not s.get('h') or not s.get('p'): errori.append(f'{f}: scena {n} senza titolo/testo')
    for n, q in enumerate(L['quiz']): domanda(q, f'quiz {n}')
    G = L.get('glossario', {})
    if not isinstance(G, dict) or any(not isinstance(v, str) or not v.strip() for v in G.values()):
        errori.append(f'{f}: "glossario" deve essere {{"parola": "spiegazione"}}')
    else:
        testo = ' '.join(s.get('p', '') for s in L['scene']).lower()
        for w in G:
            if w.lower() not in testo: print(f'Attenzione: {f}: la parola "{w}" del glossario non compare nelle schede')
    a = L.get('audio')
    mancanti = 0
    if a:
        chiavi = []
        for n, s in enumerate(L['scene']):
            chiavi += [f's{n}', f's{n}ok', f's{n}no'] if s.get('q') else [f's{n}']
        for n in range(len(L['quiz'])): chiavi += [f'q{n}', f'q{n}g', f'q{n}s']
        chiavi += [f'g{n}' for n in range(len(L.get('glossario') or {}))]
        mancanti = sum(not os.path.exists(os.path.join(a, c + '.mp3')) for c in chiavi)
        if mancanti: print(f'Attenzione: {f} ha {mancanti} audio mancanti (userà la voce del dispositivo)')
    elenco.append({
        'file': f, 'v': hashlib.sha1(raw).hexdigest()[:8], 'id': L['id'], 'data': L.get('data', ''),
        'liv': L['liv'], 'classe': L['classe'], 'materia': L['materia'], 'titolo': L['titolo'],
        'ns': len(L['scene']), 'nq': len(L['quiz']), 'esempio': bool(L.get('esempio')),
        'cover': L['scene'][0].get('pic', ''),
        # versione degli audio: cambia quando vengono rigenerati (serve alla copia offline sull'iPad)
        'av': hashlib.sha1(open(os.path.join(a, 'manifest.json'), 'rb').read()).hexdigest()[:8]
              if a and os.path.exists(os.path.join(a, 'manifest.json')) else '',
    })

if errori:
    print('ERRORI:'); [print(' -', e) for e in errori]; sys.exit(1)
ids = [l['id'] for l in elenco]
if len(ids) != len(set(ids)): print('ERRORE: id ripetuti', ids); sys.exit(1)
elenco.sort(key=lambda l: l['data'], reverse=True)
elenco.sort(key=lambda l: l['esempio'])
mc = 'audio/comuni/manifest.json'
comuni_av = hashlib.sha1(open(mc, 'rb').read()).hexdigest()[:8] if os.path.exists(mc) else ''
json.dump({'lezioni': elenco, 'comuni': comuni_av}, open('elenco.json', 'w'), ensure_ascii=False, separators=(',', ':'))
print(f'elenco.json: {len(elenco)} lezioni, {os.path.getsize("elenco.json")//1024} KB')
