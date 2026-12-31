#!/usr/bin/env python3
"""Audio delle lezioni con Chatterbox, in tre fasi (usate da .github/workflows/audio-lezioni.yml):

  piano    -> confronta i testi con audio/<id>/manifest.json e scrive lavori.json con le frasi da (ri)generare,
              divise in blocchi bilanciati; stampa il numero di blocchi.
  genera N -> genera le frasi del blocco N in out/<id>/<chiave>.mp3 (+ out/fatti-N.json)
  applica  -> copia gli mp3 in audio/<id>/ e aggiorna i manifest.

Le chiavi devono restare quelle usate da index.html: s{i}, s{i}ok, s{i}no, q{j}, q{j}g, q{j}s, g{n} (glossario)."""
import difflib, glob, hashlib, json, math, os, re, shutil, subprocess, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
VOCE = 'chatterbox-mtl-v3-sara'          # cambiando questo valore si rigenerano tutti gli audio
MAX_BLOCCHI = 20                    # runner in parallelo (gratis fino a 20 su repo pubblico)
RIF = 'tools/voci/rif/sara.wav'    # voce di riferimento italiana (accento e timbro)
SEC_PER_CARATTERE = 0.75            # stima del tempo di calcolo, solo per bilanciare i blocchi


def testi(L):
    """Testi letti. I "___" delle domande da completare diventano una pausa (…)."""
    T = {}
    for i, s in enumerate(L['scene']):
        if s.get('q'):
            T[f's{i}'] = s['q']; T[f's{i}ok'] = s['s']; T[f's{i}no'] = 'Non proprio. ' + s.get('hint', 'Riprova.')
        else:
            T[f's{i}'] = s['h'] + ('' if s['h'].rstrip()[-1:] in '.?!:…' else '.') + ' ' + s['p']
    for j, q in enumerate(L['quiz']):
        T[f'q{j}'] = q['q']; T[f'q{j}g'] = 'Giusto! ' + q['s']; T[f'q{j}s'] = q['s']
    for n, (w, d) in enumerate((L.get('glossario') or {}).items()):
        T[f'g{n}'] = w + ('' if w.rstrip()[-1:] in '.?!' else '.') + ' ' + d
    return {k: re.sub(r'_{3,}', '…', v) for k, v in T.items()}


def impronta(testo, liv):
    from testo import accenti
    base = f'{VOCE}|{liv}|{testo}'
    acc = accenti(testo)
    if acc != testo: base += '|acc|' + acc        # cambia solo per le frasi con parole corrette dal dizionario
    return hashlib.sha1(base.encode()).hexdigest()[:12]


def cartella(L):
    return (L.get('audio') or f"audio/{L['id']}/").rstrip('/')


MAX_DOMANDE = 10   # frasi del risultato del quiz pronte fino a quiz di 10 domande


def risultato(ok, n):
    """Stessa frase che mostra la pagina alla fine del quiz (index.html, funzione render)."""
    stelle = 3 if ok == n else 2 if ok >= n * 0.6 else 1 if ok > 0 else 0
    inizio = 'Nessuna risposta giusta' if ok == 0 else 'Una risposta giusta' if ok == 1 else f'{ok} risposte giuste'
    fine = 'Perfetto, hai capito tutto!' if stelle == 3 else 'Molto bene! Ripassa quelle sbagliate.' if stelle == 2 else 'Rivediamo insieme la lezione: ce la fai!'
    return f'{inizio} su {n}. {fine}'


def comuni():
    """Frasi uguali per tutte le lezioni, in audio/comuni/ (chiavi r<giuste>_<domande>)."""
    return {'id': 'comuni', 'liv': 'me', 'audio': 'audio/comuni/'}, \
           {f'r{ok}_{n}': risultato(ok, n) for n in range(1, MAX_DOMANDE + 1) for ok in range(n + 1)}


def piano():
    lavori = []
    gruppi = [(json.load(open(f)), None) for f in sorted(glob.glob('lezione-*.json'))] + [comuni()]
    for L, T in gruppi:
        d = cartella(L)
        man = json.load(open(f'{d}/manifest.json')) if os.path.exists(f'{d}/manifest.json') else {}
        for k, t in (T or testi(L)).items():
            h = impronta(t, L['liv'])
            if man.get(k) != h or not os.path.exists(f'{d}/{k}.mp3'):
                lavori.append({'dir': d, 'chiave': k, 'testo': t, 'liv': L['liv'], 'hash': h})
    n = min(MAX_BLOCCHI, max(1, math.ceil(sum(len(l['testo']) for l in lavori) * SEC_PER_CARATTERE / 240))) if lavori else 0
    blocchi = [[] for _ in range(n)]; peso = [0] * n
    for l in sorted(lavori, key=lambda x: -len(x['testo'])):          # bilanciamento: il più lungo al blocco più leggero
        b = peso.index(min(peso)); blocchi[b].append(l); peso[b] += len(l['testo'])
    json.dump(blocchi, open('lavori.json', 'w'), ensure_ascii=False)
    stima = max(peso) * SEC_PER_CARATTERE / 60 if peso else 0
    print(f'{len(lavori)} frasi da generare in {n} blocchi (circa {stima:.0f} min di calcolo per blocco)', file=sys.stderr)
    return n


def spezza(t, maxc=260):
    """Chatterbox rende meglio su pezzi brevi: divide per frasi, unendo quelle corte."""
    frasi = re.split(r'(?<=[.!?…:;])\s+', t); pezzi, cur = [], ''
    for fr in frasi:
        if cur and len(cur) + len(fr) + 1 > maxc: pezzi.append(cur); cur = fr
        else: cur = (cur + ' ' + fr).strip()
    if cur:
        # una coda di poche parole letta da sola viene storpiata: resta unita alla frase prima
        if pezzi and len(cur) < 40: pezzi[-1] += ' ' + cur
        else: pezzi.append(cur)
    return pezzi


def ffmpeg():
    try:
        import imageio_ffmpeg; return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return 'ffmpeg'


def parole(t):
    """Parole senza accenti grafici, per confrontare testo e trascrizione di Whisper."""
    import unicodedata
    from testo import normalizza
    t = unicodedata.normalize('NFD', normalizza(t).lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.findall(r"[a-z]+", t)


def genera(n):
    """Per ogni pezzo: genera, fa riascoltare a Whisper e confronta col testo; fino a 4 tentativi, tiene il migliore."""
    import torch, torchaudio as ta
    from testo import normalizza, accenti
    from faster_whisper import WhisperModel
    _load = torch.load
    torch.load = lambda *a, **kw: _load(*a, **{**kw, 'map_location': torch.device('cpu')})
    torch.set_num_threads(os.cpu_count() or 4)
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
    blocco = json.load(open('lavori.json'))[n]
    m = ChatterboxMultilingualTTS.from_pretrained(device='cpu')
    asr = WhisperModel('small', device='cpu', compute_type='int8')
    pausa = torch.zeros(1, int(m.sr * 0.25))
    FF = ffmpeg()

    def voto(wav, testo):
        tmp = f'/tmp/chk{n}.wav'; ta.save(tmp, wav, m.sr)
        segs, _ = asr.transcribe(tmp, language='it', beam_size=1)
        sentito = ' '.join(x.text for x in segs)
        sim = difflib.SequenceMatcher(None, parole(testo), parole(sentito)).ratio()
        durata, attesa = wav.shape[1] / m.sr, len(testo) / 11.0
        if durata > attesa * 1.9 + 1.5: sim *= 0.7          # troppo lungo: suoni inventati in coda
        return sim, sentito

    fatti = []
    for j, l in enumerate(blocco):
        t0 = time.time(); pezzi, voti = [], []
        for p in spezza(accenti(normalizza(l['testo']))):
            migliore = None
            for temp in (0.8, 0.65, 0.5, 0.7):
                try: wav = m.generate(p, language_id='it', temperature=temp, audio_prompt_path=RIF, cfg_weight=0.3)
                except TypeError: wav = m.generate(p, language_id='it', audio_prompt_path=RIF)
                sim, sentito = voto(wav, p)
                if migliore is None or sim > migliore[0]: migliore = (sim, wav, sentito)
                if sim >= 0.96: break
                print(f'   riprovo (somiglianza {sim:.2f}): sentito "{sentito[:80]}"', flush=True)
            print(f'   scelto {migliore[0]:.2f} {l["chiave"]}: "{migliore[2]}"', flush=True)
            pezzi.append(migliore[1]); voti.append(migliore[0])
        wav = torch.cat([x for p in pezzi for x in (p, pausa)][:-1], dim=1)
        tmp = f'/tmp/a{n}.wav'; ta.save(tmp, wav, m.sr)
        dst = f"out/{l['dir']}/{l['chiave']}.mp3"; os.makedirs(os.path.dirname(dst), exist_ok=True)
        filtro = 'silenceremove=start_periods=1:start_threshold=-45dB' + ',atempo=0.9'
        subprocess.run([FF, '-y', '-v', 'error', '-i', tmp, '-af', filtro, '-ac', '1', '-b:a', '64k', dst], check=True)
        fatti.append({'dir': l['dir'], 'chiave': l['chiave'], 'hash': l['hash'], 'voto': round(min(voti), 2)})
        print(f"[{j + 1}/{len(blocco)}] {l['dir']}/{l['chiave']} voto {min(voti):.2f} {time.time() - t0:.0f}s", flush=True)
    json.dump(fatti, open(f'out/fatti-{n}.json', 'w'))


def applica():
    tot = 0
    for f in glob.glob('out/fatti-*.json'):
        for x in json.load(open(f)):
            src = f"out/{x['dir']}/{x['chiave']}.mp3"
            if not os.path.exists(src): continue
            os.makedirs(x['dir'], exist_ok=True); shutil.copy(src, f"{x['dir']}/{x['chiave']}.mp3")
            mp = f"{x['dir']}/manifest.json"
            man = json.load(open(mp)) if os.path.exists(mp) else {}
            man[x['chiave']] = x['hash']; json.dump(man, open(mp, 'w'), indent=1, sort_keys=True); tot += 1
    print(tot, 'audio aggiornati')
    deboli = [x for f in glob.glob('out/fatti-*.json') for x in json.load(open(f)) if x.get('voto', 1) < 0.85]
    for x in deboli: print(f"Da riascoltare: {x['dir']}/{x['chiave']} (voto {x['voto']})")


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'piano': print(piano())
    elif cmd == 'genera': genera(int(sys.argv[2]))
    elif cmd == 'applica': applica()
