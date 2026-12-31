"""Prepara il testo per la voce: numeri, sigle e simboli scritti in parole (italiano)."""
import re
from num2words import num2words

MESI = 'gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre'
ROMANI = {'I': 1, 'V': 5, 'X': 10, 'L': 50, 'C': 100, 'D': 500, 'M': 1000}
SIGLE = [(r'\ba\.\s?C\.', 'avanti Cristo'), (r'\bd\.\s?C\.', 'dopo Cristo'), (r'°\s?C\b', ' gradi'), (r'°', ' gradi'),
         (r'%', ' per cento'), (r'\bkm\b', 'chilometri'), (r'\bkg\b', 'chili'), (r'\bcm\b', 'centimetri'),
         (r'\bmm\b', 'millimetri'), (r'\bm\b(?=\s|[.,;]|$)', 'metri'), (r'\bec(c)?\.', 'eccetera'), (r'\bnov\b', 'novembre'),
         (r'\bes\.', 'per esempio'), (r'&', ' e '), (r'\+', ' più '), (r'=', ' uguale ')]

def n(x):
    w = num2words(int(x), lang='it').replace('dicotto', 'diciotto')
    return re.sub(r'(\w{2,})tre$', r'\1tré', w)

def romano(s):
    tot, prec = 0, 0
    for ch in reversed(s):
        v = ROMANI[ch]; tot += -v if v < prec else v; prec = max(prec, v)
    return tot

def normalizza(t):
    # parentesi e trattini confondono la voce: diventano pause/spazi
    t = re.sub(r'\s*\(\s*', ', ', t); t = re.sub(r'\s*\)\s*', ', ', t)
    t = re.sub(r'(?<=[A-Za-zÀ-ÿ])-(?=[A-Za-zÀ-ÿ])', ' ', t)
    t = re.sub(r',\s*([.,;:!?])', r'\1', t)
    for pat, rep in SIGLE: t = re.sub(pat, rep, t)
    # secoli in numeri romani: "XX secolo" -> "ventesimo secolo"
    t = re.sub(r'\b([IVXLC]+)\s+(secolo|sec\.)', lambda m: num2words(romano(m[1]), lang='it', to='ordinal') + ' secolo', t)
    # date: "1 maggio" -> "primo maggio", "28 giugno" -> "ventotto giugno"
    t = re.sub(rf'\b(\d{{1,2}})\s+({MESI})', lambda m: ('primo' if m[1] in ('1', '01') else n(m[1])) + ' ' + m[2], t, flags=re.I)
    # titoli numerati "1. Evaporazione" -> "Uno. Evaporazione"
    t = re.sub(r'(^|\. )(\d+)\. ', lambda m: m[1] + n(m[2]).capitalize() + '. ', t)
    # decimali con virgola e numeri con punto delle migliaia
    t = re.sub(r'\b(\d+),(\d+)\b', lambda m: n(m[1]) + ' virgola ' + ' '.join(n(c) for c in m[2]) if m[2].startswith('0') else n(m[1]) + ' virgola ' + n(m[2]), t)
    t = re.sub(r'\b(\d{1,3}(?:\.\d{3})+)\b', lambda m: n(m[1].replace('.', '')), t)
    # intervalli di anni "1914-1918" -> "dal millenovecentoquattordici al millenovecentodiciotto"
    t = re.sub(r'\b(\d{3,4})\s?[-–]\s?(\d{3,4})\b', lambda m: n(m[1]) + ' al ' + n(m[2]), t)
    t = re.sub(r'\b\d+\b', lambda m: n(m[0]), t)
    t = re.sub(r'\s{2,}', ' ', t).strip()
    return t[:1].upper() + t[1:]

if __name__ == '__main__':
    import glob, json, sys
    prove = ['Il 28 giugno 1914 a Sarajevo.', '1. Evaporazione. Il sole scalda.', 'Nel XX secolo, il 1 maggio 1915.',
             'Dal 1914-1918 morirono 10.000.000 di persone, il 3,5% e 0,05 kg a 100 °C.', 'Nel 476 d.C. cade Roma; nel 753 a.C. nasce.']
    for p in prove: print(p, '\n  ->', normalizza(p))
    for f in glob.glob('lezione-*.json'):
        L = json.load(open(f))
        for s in L['scene'] + L['quiz']:
            for k in ('h', 'p', 'q', 's', 'hint'):
                if re.search(r'\d', s.get(k, '') or ''): print(f[:30], '|', s[k][:90], '\n  ->', normalizza(s[k])[:140])


# Parole sdrucciole che la voce sbaglia (es. "cadóno"): l'accento scritto la guida.
# Si possono aggiungere parole qui: vengono rigenerate solo le frasi che le contengono.
ACCENTI = {w.replace('à','a').replace('è','e').replace('ì','i').replace('ò','o').replace('ù','u'): w for w in """
càdono càddero divèntano èntrano esìstono fòndono fòrmano gèlano nàscono pèsano pòrtano sciòlgono sèparano
tòrnano tròvano vìvono arrìvano unìscono sparìscono dòmino scèndono prèndono vèngono rimàngono mèttono
pèrdono vìncono chiùdono rispòndono crèdono lèggono scrìvono vèdono ricèvono muòiono nàscono crèscono
antenàto antenàti ipòtesi vàlle quattòrdici dièci omìnidi omìnide omìnini bìpede bìpedi onnìvori onnìvoro onnìvora australopitèchi australopitèco laètoli
lìberano sèminano ràccolgono òccupano dìvidono decìdono sòffiano àbitano lòttano còrrono muòvono
""".split()}

def accenti(t):
    def sost(m):
        w = m.group(0); a = ACCENTI.get(w.lower())
        if not a: return w
        return a[0].upper() + a[1:] if w[0].isupper() else a
    return re.sub(r"[A-Za-z]+", sost, t)
