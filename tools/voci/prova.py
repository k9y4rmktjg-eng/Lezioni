#!/usr/bin/env python3
"""Prova voci: legge due frasi delle lezioni con un motore TTS e misura i tempi.
Uso (da GitHub Actions): python3 tools/voci/prova.py <motore>   motore = kokoro | chatterbox | xtts | edge
Scrive out/<motore>__<voce>__<el|me>.mp3 e out/<motore>.json"""
import json, os, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from testo import normalizza

ENG = sys.argv[1]
OUT = 'out'; os.makedirs(OUT, exist_ok=True)
A = json.load(open('lezione-scienze-ciclo-acqua.json'))['scene'][1]
B = json.load(open('lezione-storia-prima-guerra-mondiale.json'))['scene'][1]
C = json.load(open('lezione-storia-prima-guerra-mondiale.json'))['scene'][-1]
TESTI = {'el': A['h'] + '. ' + A['p'], 'me': B['h'] + '. ' + B['p'], 'nu': C['h'] + '. ' + C['p']}
risultati = []

def to_mp3(src, name):
    dst = f'{OUT}/{name}.mp3'
    lento = ',atempo=0.9' if ENG.startswith('rif-') else ''   # voce di riferimento: un po' più lenta
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', src, '-af',
                    'silenceremove=start_periods=1:start_threshold=-45dB' + lento, '-ac', '1', '-b:a', '64k', dst], check=True)
    d = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', dst],
                             capture_output=True, text=True).stdout.strip() or 0)
    return dst, d

def registra(voce, etichetta, fn):
    """fn(testo, liv, wav_path) genera il file; misura tempo di calcolo."""
    for liv, testo in TESTI.items():
        wav = f'/tmp/{voce}_{liv}.wav'
        t0 = time.time()
        try:
            fn(testo if ENG == 'edge' else normalizza(testo), liv, wav)
        except Exception as e:
            print('ERRORE', voce, liv, e); risultati.append({'motore': ENG, 'voce': voce, 'etichetta': etichetta, 'liv': liv, 'errore': str(e)[:300]}); continue
        calcolo = time.time() - t0
        mp3, durata = to_mp3(wav, f'{ENG}__{voce}__{liv}')
        risultati.append({'motore': ENG, 'voce': voce, 'etichetta': etichetta, 'liv': liv, 'file': os.path.basename(mp3),
                          'durata': round(durata, 1), 'calcolo': round(calcolo, 1),
                          **({'voto': round(fn.voto, 2)} if hasattr(fn, 'voto') else {})})
        print(voce, liv, f'audio {durata:.1f}s, calcolo {calcolo:.1f}s')

if ENG == 'kokoro':
    import soundfile as sf
    from kokoro_onnx import Kokoro
    k = Kokoro('/tmp/kok/kokoro-v1.0.onnx', '/tmp/kok/voices-v1.0.bin')
    for v, vel, et in [('if_sara', 0.95, 'Kokoro Sara (attuale elementari)'), ('im_nicola', 1.0, 'Kokoro Nicola (attuale medie)')]:
        def fn(t, liv, w, v=v, vel=vel):
            a, sr = k.create(t, voice=v, speed=vel, lang='it'); sf.write(w, a, sr)
        registra(v, et, fn)

elif ENG == 'chatterbox':
    import torch, torchaudio as ta
    _load = torch.load
    torch.load = lambda *a, **kw: _load(*a, **{**kw, 'map_location': torch.device('cpu')})
    torch.set_num_threads(os.cpu_count() or 4)
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
    m = ChatterboxMultilingualTTS.from_pretrained(device='cpu')
    def fn(t, liv, w):
        wav = m.generate(t, language_id='it'); ta.save(w, wav, m.sr)
    registra('default', 'Chatterbox (voce predefinita)', fn)

elif ENG.startswith('rif-'):
    # Chatterbox con una voce di riferimento italiana (clonazione dal campione)
    import difflib, re, urllib.request, torch, torchaudio as ta
    _load = torch.load
    torch.load = lambda *a, **kw: _load(*a, **{**kw, 'map_location': torch.device('cpu')})
    torch.set_num_threads(os.cpu_count() or 4)
    nome = ENG[4:]; ref = f'/tmp/rif_{nome}.wav'
    FRASE = ('Buongiorno a tutti! Oggi impariamo insieme una cosa nuova. Ascoltate con attenzione, '
             'poi proverete a rispondere alle domande: sono sicura che andrà benissimo.')
    if nome in ('sara', 'nicola'):
        import soundfile as sf
        from kokoro_onnx import Kokoro
        k = Kokoro('/tmp/kok/kokoro-v1.0.onnx', '/tmp/kok/voices-v1.0.bin')
        a, sr = k.create(FRASE, voice={'sara': 'if_sara', 'nicola': 'im_nicola'}[nome], speed=0.95, lang='it'); sf.write(ref, a, sr)
        et = f'Chatterbox + riferimento italiano Kokoro {nome.capitalize()}'
    else:
        src = f'/tmp/rif_{nome}.flac'
        urllib.request.urlretrieve(f'https://storage.googleapis.com/chatterbox-demo-samples/mtl_prompts/it_{nome}.flac', src)
        subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', src, '-ac', '1', ref], check=True)
        et = f'Chatterbox + riferimento italiano Resemble ({"uomo" if nome.startswith("m") else "donna"} {nome[1:]})'
    shutil_ref = f'{OUT}/rif-{nome}__campione__ref.mp3'
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', ref, '-ac', '1', '-b:a', '64k', shutil_ref], check=True)
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
    from faster_whisper import WhisperModel
    m = ChatterboxMultilingualTTS.from_pretrained(device='cpu')
    asr = WhisperModel('small', device='cpu', compute_type='int8')
    from audio_lezioni import spezza, parole
    def fn(t, liv, w):
        pausa = torch.zeros(1, int(m.sr * 0.25))
        def gen(p):
            try: return m.generate(p, language_id='it', audio_prompt_path=ref, cfg_weight=0.3)   # ritmo più calmo
            except TypeError: return m.generate(p, language_id='it', audio_prompt_path=ref)
        pezzi = [gen(p) for p in spezza(t)]
        ta.save(w, torch.cat([x for p in pezzi for x in (p, pausa)][:-1], dim=1), m.sr)
        segs, _ = asr.transcribe(w, language='it', beam_size=1)
        fn.voto = difflib.SequenceMatcher(None, parole(t), parole(' '.join(x.text for x in segs))).ratio()
    registra('rif', et, fn)
    for r in risultati:
        r.setdefault('campione', os.path.basename(shutil_ref))

elif ENG == 'xtts':
    os.environ['COQUI_TOS_AGREED'] = '1'
    from TTS.api import TTS
    tts = TTS('tts_models/multilingual/multi-dataset/xtts_v2')
    for spk, et in [('Daisy Studious', 'XTTS-v2 Daisy (donna)'), ('Damien Black', 'XTTS-v2 Damien (uomo)')]:
        def fn(t, liv, w, spk=spk):
            tts.tts_to_file(text=t, speaker=spk, language='it', file_path=w)
        registra(spk.split()[0].lower(), et, fn)

elif ENG == 'edge':
    for v, et in [('it-IT-IsabellaNeural', 'Microsoft Isabella (donna)'), ('it-IT-ElsaNeural', 'Microsoft Elsa (donna)'),
                  ('it-IT-DiegoNeural', 'Microsoft Diego (uomo)'), ('it-IT-GiuseppeMultilingualNeural', 'Microsoft Giuseppe (uomo)')]:
        def fn(t, liv, w, v=v):
            subprocess.run(['edge-tts', '--voice', v, '--rate=' + ('-5%' if liv == 'el' else '+0%'), '--text', t,
                            '--write-media', w.replace('.wav', '.mp3')], check=True)
            os.rename(w.replace('.wav', '.mp3'), w)
        registra(v.split('-')[2].replace('Neural', '').replace('Multilingual', '').lower(), et, fn)

json.dump(risultati, open(f'{OUT}/{ENG}.json', 'w'), ensure_ascii=False, indent=1)
