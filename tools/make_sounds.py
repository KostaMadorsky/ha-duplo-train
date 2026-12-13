"""Cut the built-in train sounds out of the downloaded recordings.

1. Download the recordings and their credits into <dir>/orig with fetch_commons.py
   (the titles are the Commons file names in SOUNDS and OPTIONAL below).
2. Convert each to 16-bit mono 22,050 Hz WAV in <dir>/full, e.g.
   ffmpeg -i orig/Nathan_P5.ogg -ac 1 -ar 22050 -c:a pcm_s16le full/Nathan_P5.wav
3. py -3 -I make_sounds.py <dir> custom_components/duplo_train/sounds

Writes 8-bit mono 22,050 Hz WAV files, index.json and CREDITS.md. Needs numpy.
"""
import json
import os
import sys
import wave

import numpy as np

SRC, OUT = sys.argv[1], sys.argv[2]
RATE = 22050
MAX = (RATE * 5) // 128 * 128
meta = {os.path.splitext(k)[0]: v for k, v in json.load(open(os.path.join(SRC, 'orig', 'meta.json'), encoding='utf-8')).items()}


def load(name):
    with wave.open(os.path.join(SRC, 'full', name + '.wav')) as w:
        return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float64) / 32768


def cut(name, start, end):
    x = load(name)
    return x[int(start * RATE):int(end * RATE)]


def highpass(x, hz=180):
    # The train's speaker plays almost nothing this low; removing it leaves room for loudness.
    spec = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / RATE)
    spec *= 1 / np.sqrt(1 + (hz / np.maximum(f, 1)) ** 4)
    return np.fft.irfft(spec, len(x))


def fades(x, fade_in=0.005, fade_out=0.04):
    x = x.copy()
    a, b = int(fade_in * RATE), int(fade_out * RATE)
    if a: x[:a] *= np.linspace(0, 1, a)
    if b: x[-b:] *= np.linspace(1, 0, b)
    return x


def finish(x):
    x = highpass(x - x.mean())[:MAX]
    x = fades(x)
    x = x / (np.abs(x).max() or 1) * 0.98
    x = np.tanh(1.5 * x) / np.tanh(1.5)  # same soft clip as the card applies to recordings
    rng = np.random.default_rng(0)
    dither = (rng.random(len(x)) - rng.random(len(x)))
    return np.clip(np.round(128 + x * 126 + dither * 0.5), 0, 255).astype(np.uint8).tobytes()


def credit(name):
    m = meta[name]
    return {'credit': m['artist'], 'license': m['license'], 'source': m['page']}


def spec_sound(sid, name, parts):
    """parts: list of (file, start, end, gain)."""
    pieces = []
    sources = []
    for file, start, end, gain in parts:
        pieces.append(fades(cut(file, start, end), 0.005, 0.03) * gain)
        sources.append(file)
    return sid, name, np.concatenate(pieces), sources


SOUNDS = [
    spec_sound('steam_whistle', 'Steam whistle', [('WWS_SteamWhistle', 0.6, 5.6, 1)]),
    spec_sound('steam_toot', 'Steam toot', [('Parovoz_sound', 0.0, 3.4, 1)]),
    spec_sound('steam_chug', 'Steam train chugging', [('Steam_engine', 31.0, 36.0, 1)]),
    spec_sound('steam_departure', 'All aboard!', [
        ('WWS_SignallingWhistle', 0.25, 1.05, 0.8),
        ('WWS_SteamWhistle', 0.6, 2.2, 1),
        ('Steam_engine', 31.0, 33.6, 1),
    ]),
    spec_sound('big_steam', 'Big steam engine', [('South_Australian_Railways_Garratt_406_starts_off', 26.0, 31.0, 1)]),
    spec_sound('steam_start', 'Steam engine pulling away', [('WWS_SteamlocomotiveS06_0188211starting', 8.0, 13.0, 1)]),
    spec_sound('mountain_train', 'Mountain railway', [('Cogwheel_loco_Rigi_vsb', 12.5, 17.5, 1)]),
    spec_sound('diesel_horn', 'Diesel horn', [('Nathan_P5', 0.85, 3.4, 1)]),
    spec_sound('air_horn', 'Air horn', [('AirChime_K5LA', 0.6, 5.0, 1)]),
    spec_sound('short_horn', 'Short horn', [('Teplovoz_sound', 0.0, 3.0, 1)]),
    spec_sound('guard_whistle', "Guard's whistle", [('WWS_SignallingWhistle', 0.2, 3.0, 1)]),
    spec_sound('clickety_clack', 'Clickety-clack', [('Rail_Joint_sound_OER_VSE', 1.6, 6.6, 1)]),
]
OPTIONAL = [
    ('crossing_bell', 'Level crossing bell', 'Il_segnale_acustico_di_un_passaggio_a_livello_automatico', 1.0, 6.0),
    ('station_chime', 'Station chime', 'CityRail_Chime', 0.0, 1.6),
    ('jp_steam_whistle', 'Japanese steam whistle', 'C57180.kiteki.2', 0.0, 5.0),
]
for sid, name, file, a, b in OPTIONAL:
    if os.path.exists(os.path.join(SRC, 'full', file + '.wav')) and file in meta:
        SOUNDS.append(spec_sound(sid, name, [(file, a, b, 1)]))

os.makedirs(OUT, exist_ok=True)
index = []
for sid, name, x, sources in SOUNDS:
    data = finish(x)
    with wave.open(os.path.join(OUT, sid + '.wav'), 'wb') as w:
        w.setnchannels(1); w.setsampwidth(1); w.setframerate(RATE); w.writeframes(data)
    creds = [credit(s) for s in dict.fromkeys(sources)]
    entry = {'id': sid, 'name': name, 'file': sid + '.wav', 'seconds': round(len(data) / RATE, 2),
             'credit': '; '.join(dict.fromkeys(c['credit'] for c in creds)),
             'license': '; '.join(dict.fromkeys(c['license'] for c in creds)),
             'source': [c['source'] for c in creds] if len(creds) > 1 else creds[0]['source']}
    index.append(entry)
    print(f"{sid:18} {entry['seconds']:5.2f}s {entry['license']:24} {entry['credit']}")
json.dump(index, open(os.path.join(OUT, 'index.json'), 'w', encoding='utf-8', newline='\n'), indent=2, ensure_ascii=False)

lines = ['# Built-in sounds', '',
         'Cut from recordings on Wikimedia Commons: high-passed at 180 Hz, normalised, softly',
         'clipped and converted to 8-bit mono 22,050 Hz, the format the train plays.', '',
         '| Sound | Recording | By | Licence |', '|---|---|---|---|']
for e in index:
    srcs = e['source'] if isinstance(e['source'], list) else [e['source']]
    links = ', '.join(f"[{s.rsplit('File:', 1)[-1].replace('_', ' ')}]({s})" for s in srcs)
    lines.append(f"| {e['name']} | {links} | {e['credit']} | {e['license']} |")
open(os.path.join(OUT, 'CREDITS.md'), 'w', encoding='utf-8', newline='\n').write('\n'.join(lines) + '\n')
