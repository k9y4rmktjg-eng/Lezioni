#!/usr/bin/env python3
"""Costruisce prova-voci/index.html dai risultati in prova-voci/<motore>.json (accanto agli mp3)."""
import glob, html, json, os

R = []
for f in sorted(glob.glob('prova-voci/*.json')): R += json.load(open(f))
voci = {}
for r in R: voci.setdefault((r['motore'], r['voce']), []).append(r)
ordine = ['rif-f1', 'rif-sara', 'rif-m1', 'rif-nicola', 'chatterbox', 'xtts', 'edge', 'kokoro']
righe = []
for (mot, v), rs in sorted(voci.items(), key=lambda x: ordine.index(x[0][0]) if x[0][0] in ordine else 9):
    et = html.escape(rs[0]['etichetta'])
    celle = []
    for liv, nome in [('el', 'Elementari – Il ciclo dell\'acqua'), ('me', 'Medie – Prima guerra mondiale'), ('nu', 'Medie – Date e numeri')]:
        r = next((x for x in rs if x['liv'] == liv), None)
        if not r: continue
        if r.get('errore'):
            celle.append(f'<div class="c"><b>{nome}</b><p class="err">Errore: {html.escape(r["errore"])}</p></div>')
        else:
            x = r['calcolo'] / max(r['durata'], 0.1)
            celle.append(f'<div class="c"><b>{nome}</b><audio controls preload="none" src="{r["file"]}"></audio>'
                         f'<p class="t">{"<b>Comprensibilità (Whisper): %d%%</b> · " % round(r["voto"]*100) if "voto" in r else ""}audio {r["durata"]:.0f} s · calcolo {r["calcolo"]:.0f} s ({x:.1f}× il tempo reale)</p></div>')
    camp = rs[0].get('campione')
    if camp: celle.insert(0, f'<div class="c"><b>Voce di riferimento (campione)</b><audio controls preload="none" src="{camp}"></audio></div>')
    righe.append(f'<section><h2>{et}</h2>{"".join(celle)}</section>')

pagina = f'''<!DOCTYPE html><html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Prova voci – Lezioni</title><style>
body{{margin:0;font:17px/1.5 -apple-system,system-ui,sans-serif;background:#fbfcff;color:#18212f}}
.w{{max-width:860px;margin:0 auto;padding:24px 18px 60px}}h1{{color:#1f56d6;margin:0 0 6px}}
section{{background:#fff;border:2px solid #e3e8f2;border-radius:18px;padding:16px 18px;margin:16px 0}}
h2{{margin:0 0 10px;font-size:21px}}.c{{margin:10px 0}}audio{{width:100%;margin-top:6px}}
.t{{margin:4px 0 0;font-size:13px;color:#5b6678}}.err{{color:#d23b33;font-size:14px}}
</style></head><body><div class="w"><h1>Prova voci</h1>
<p><b>Novità (11 dicembre):</b> in alto Chatterbox con una <b>voce di riferimento italiana</b>, da confrontare con Chatterbox predefinito (più in basso). La “comprensibilità” è quanto un riconoscimento vocale capisce le parole giuste.</p><p>Stesse frasi lette da voci diverse. Ascoltale con le cuffie e scegli una voce per le <b>elementari</b> e una per le <b>medie</b>.</p>
{"".join(righe)}
<p class="t">Il “calcolo” è il tempo impiegato dai computer di GitHub: indica quanto è lenta la voce da generare.</p>
</div></body></html>'''
os.makedirs('prova-voci', exist_ok=True)
open('prova-voci/index.html', 'w').write(pagina)
print(len(righe), 'voci nella pagina')
