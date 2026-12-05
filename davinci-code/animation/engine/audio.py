# -*- coding: utf-8 -*-
"""音效与背景音乐全部用代码合成；最后把配音、音效、BGM 混成一条立体声。"""
import wave

import numpy as np

SR = 44100
rng = np.random.default_rng(7)


def _t(d):
    return np.arange(int(SR * d)) / SR


def env(d, a=0.003, decay=6.0):
    t = _t(d)
    e = np.exp(-t * decay)
    na = max(1, int(SR * a))
    e[:na] *= np.linspace(0, 1, na)
    return e


def tone(f, d, decay=6.0, partials=((1, 1.0),), a=0.003):
    t = _t(d)
    s = sum(amp * np.sin(2 * np.pi * f * k * t) for k, amp in partials)
    return s * env(d, a, decay)


def noise(d):
    return rng.standard_normal(int(SR * d))


def lowpass(x, cutoff):
    a = np.exp(-2 * np.pi * cutoff / SR)
    y = np.empty_like(x)
    acc = 0.0
    for i, v in enumerate(x):   # 只用在很短的音效上
        acc = (1 - a) * v + a * acc
        y[i] = acc
    return y


def highpass(x, cutoff):
    return x - lowpass(x, cutoff)


def sweep(f0, f1, d, decay=4.0):
    t = _t(d)
    f = np.linspace(f0, f1, len(t))
    ph = 2 * np.pi * np.cumsum(f) / SR
    return np.sin(ph) * env(d, 0.003, decay)


def norm(x, peak=1.0):
    m = np.max(np.abs(x)) or 1.0
    return x / m * peak


# ───────────────────────── 音效 ─────────────────────────
def sfx(name, arg=None):
    if name == 'deal':
        return norm(highpass(noise(0.03), 2500) * env(0.03, 0.001, 120) + 0.4 * tone(1900, 0.03, 90), 0.35)
    if name == 'draw':
        d = 0.32
        n = noise(d) * np.sin(np.linspace(0, np.pi, int(SR * d))) ** 2
        return norm(highpass(n, 1500), 0.3)
    if name == 'place':
        body = tone(520, 0.12, 40, ((1, 1), (1.5, .5), (2.7, .2)))
        click = highpass(noise(0.008), 3000) * 0.5
        body[:len(click)] += click
        return norm(body, 0.55)
    if name == 'flip':
        return norm(0.6 * highpass(noise(0.05), 3000) * env(0.05, 0.001, 70) + sweep(1300, 2600, 0.05, 50), 0.4)
    if name == 'pop':
        return norm(sweep(420, 980, 0.08, 30), 0.4)
    if name == 'correct':
        a = tone(1318.5, 0.5, 6, ((1, 1), (2, .3), (3, .1)))
        b = tone(1975.5, 0.7, 5, ((1, 1), (2, .3), (3, .1)))
        out = np.zeros(int(SR * 0.85))
        out[:len(a)] += a
        o = int(SR * 0.1)
        out[o:o + len(b)] += b
        return norm(out, 0.5)
    if name == 'wrong':
        d = 0.34
        t = _t(d)
        f = np.linspace(190, 140, len(t))
        sq = np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR))
        return norm(lowpass(sq, 900) * env(d, 0.005, 7), 0.4)
    if name == 'drumroll':
        d = arg or 1.0
        t = _t(d)
        roll = highpass(noise(d), 1200) * (0.55 + 0.45 * np.abs(np.sin(2 * np.pi * 9 * t)))
        ramp = np.linspace(0.3, 1.0, len(t))
        return norm(roll * ramp, 0.22)
    if name == 'win':
        out = np.zeros(int(SR * 1.6))
        for i, f in enumerate([523.25, 659.25, 783.99, 1046.5]):
            n = tone(f, 1.2 if i == 3 else 0.5, 3.5, ((1, 1), (2, .4), (3, .15)))
            o = int(SR * 0.12 * i)
            out[o:o + len(n)] += n
        return norm(out, 0.55)
    if name == 'whoosh':
        d = 0.55
        n = noise(d) * np.sin(np.linspace(0, np.pi, int(SR * d))) ** 3
        return norm(lowpass(n, 2500), 0.3)
    if name == 'flick':
        return norm(tone(2600, 0.15, 30, ((1, 1), (1.42, .6))), 0.4)
    if name == 'spin':
        d = arg or 2.0
        out = np.zeros(int(SR * d))
        tt = 0.0
        gap = 0.16
        while tt < d - 0.05:
            p = tone(3200 + 300 * rng.random(), 0.06, 60, ((1, 1), (1.5, .4)))
            o = int(SR * tt)
            out[o:o + len(p)] += p[:len(out) - o]
            tt += gap
            gap = max(0.07, gap * 0.94)
        return norm(out, 0.25)
    if name == 'clink':
        return norm(tone(3000, 0.6, 7, ((1, 1), (1.41, .6), (1.87, .4), (2.6, .2))), 0.45)
    if name == 'tada':
        out = np.zeros(int(SR * 1.0))
        for f in (783.99, 987.77, 1174.66):
            n = tone(f, 0.9, 4, ((1, 1), (2, .3)))
            out[:len(n)] += n
        return norm(out, 0.45)
    if name == 'stamp':
        return norm(tone(90, 0.25, 18) + 0.5 * lowpass(noise(0.25), 600) * env(0.25, 0.001, 25), 0.55)
    if name == 'reveal':
        return norm(sweep(600, 1400, 0.12, 20) + 0.3 * highpass(noise(0.12), 2000) * env(0.12, 0.001, 30), 0.4)
    raise KeyError(name)


# ───────────────────────── 背景音乐 ─────────────────────────
NOTE = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}


def hz(n):
    """'C5' -> 频率"""
    name, octv = n[:-1], int(n[-1])
    semi = NOTE[name[0]] + (1 if '#' in name else 0) - (1 if 'b' in name[1:] else 0)
    return 440.0 * 2 ** ((semi - 9) / 12 + (octv - 4))


def musicbox(f, d=1.4):
    return tone(f, d, 3.2, ((1, 1), (2, .28), (3.01, .1), (4.2, .04)), a=0.004)


def pad(freqs, d):
    t = _t(d)
    s = sum(np.sin(2 * np.pi * f * t + i) for i, f in enumerate(freqs)) / len(freqs)
    a = np.minimum(1, t / 0.6) * np.minimum(1, (d - t) / 0.6)
    return s * a


def _loop(chords, bpm, pattern, octave_shift, bars, pulse=False, shimmer=None):
    beat = 60 / bpm
    bar = beat * 4
    total = bar * bars
    out = np.zeros(int(SR * (total + 2)))
    for b in range(bars):
        notes = chords[b % len(chords)]
        t0 = b * bar
        for k, idx in enumerate(pattern):
            n = notes[idx % len(notes)]
            f = hz(n) * (2 ** octave_shift)
            s = musicbox(f) * (0.55 if k % 2 else 0.75)
            o = int(SR * (t0 + k * bar / len(pattern)))
            out[o:o + len(s)] += s[:len(out) - o]
        p = pad([hz(x) / 2 for x in notes[:3]], bar + 0.4) * 0.22
        o = int(SR * t0)
        out[o:o + len(p)] += p[:len(out) - o]
        if pulse:
            for q in (0, 2):
                th = tone(55, 0.35, 9) * 0.9
                o = int(SR * (t0 + q * beat))
                out[o:o + len(th)] += th[:len(out) - o]
    if shimmer:
        t = _t(len(out) / SR)
        out += 0.05 * np.sin(2 * np.pi * hz(shimmer) * t) * (0.5 + 0.5 * np.sin(2 * np.pi * 0.25 * t))
    return out[:int(SR * total)]


def bgm_light():
    chords = [['C4', 'E4', 'G4', 'C5'], ['A3', 'C4', 'E4', 'A4'], ['F3', 'A3', 'C4', 'F4'], ['G3', 'B3', 'D4', 'G4']]
    return _loop(chords, 92, [0, 2, 1, 2, 3, 2, 1, 2], 1, 16)


def bgm_tense():
    chords = [['A3', 'C4', 'E4', 'A4'], ['F3', 'A3', 'C4', 'F4'], ['D3', 'F3', 'A3', 'D4'], ['E3', 'G#3', 'B3', 'E4']]
    return _loop(chords, 76, [0, 2, 1, 3], 1, 16, pulse=True, shimmer='E6')


def bgm_end():
    chords = [['F3', 'A3', 'C4', 'F4'], ['G3', 'B3', 'D4', 'G4'], ['E3', 'G3', 'B3', 'E4'], ['A3', 'C4', 'E4', 'A4'],
              ['F3', 'A3', 'C4', 'F4'], ['G3', 'B3', 'D4', 'G4'], ['C4', 'E4', 'G4', 'C5'], ['C4', 'E4', 'G4', 'C5']]
    return _loop(chords, 84, [0, 1, 2, 3, 2, 1, 2, 3], 1, 8)


# ───────────────────────── 读写与效果 ─────────────────────────
def read_wav(path):
    with wave.open(path) as w:
        sr = w.getframerate()
        x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
        if w.getnchannels() == 2:
            x = x.reshape(-1, 2).mean(axis=1)
    if sr != SR:
        n = int(len(x) * SR / sr)
        x = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)
    return x


def fftconv(x, ir):
    n = len(x) + len(ir) - 1
    size = 1 << (n - 1).bit_length()
    return np.fft.irfft(np.fft.rfft(x, size) * np.fft.rfft(ir, size), size)[:n]


_IR = None


def reverb(x):
    """心声：小房间混响 + 轻微低通，听起来像在脑子里。"""
    global _IR
    if _IR is None:
        d = 0.9
        t = _t(d)
        ir = rng.standard_normal(len(t)) * np.exp(-t * 6.5) * 0.18
        ir[0] = 1.0
        for dt, g in ((0.031, .35), (0.047, .25), (0.083, .18)):
            ir[int(dt * SR)] += g
        _IR = ir
    wet = fftconv(x, _IR)
    wet = np.concatenate([lowpass_fast(wet, 5500)])
    return wet / (np.max(np.abs(wet)) or 1) * np.max(np.abs(x))


def lowpass_fast(x, cutoff):
    """FFT 低通（给长信号用）。"""
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    X *= 1 / (1 + (f / cutoff) ** 4)
    return np.fft.irfft(X, len(x))


def mix(T, out_path):
    n = int(SR * (T.end + 1.5))
    L = np.zeros(n, np.float32)
    R = np.zeros(n, np.float32)

    def add(t, x, gain, pan):
        o = int(t * SR)
        if o >= n:
            return
        x = x[:n - o] * gain
        lg = np.sqrt(0.5 * (1 - pan)) * 1.4142
        rg = np.sqrt(0.5 * (1 + pan)) * 1.4142
        L[o:o + len(x)] += x * min(lg, 1.0)
        R[o:o + len(x)] += x * min(rg, 1.0)

    cache = {}
    for t, kind, payload, gain, pan in T.audio:
        if kind in ('voice', 'think'):
            x = read_wav(payload)
            # 两个声库音量差很多（Melo 比华燕小 8dB 左右）：每句统一到相同的有效响度
            act = x[np.abs(x) > 0.02]
            if len(act):
                x = x * (0.11 / np.sqrt(np.mean(act ** 2)))
                pk = np.max(np.abs(x))
                if pk > 0.95:
                    x = x * (0.95 / pk)
            if kind == 'think':
                x = reverb(x)
            add(t, x * 0.9, gain, pan)
        else:
            name, arg = (payload if isinstance(payload, tuple) else (payload, None))
            k = (name, arg)
            if k not in cache:
                cache[k] = sfx(name, arg).astype(np.float32)
            add(t, cache[k], gain * 0.8, pan)

    # BGM：按情绪分段，交叉淡化；有人说话时自动压低
    loops = {'light': bgm_light(), 'tense': bgm_tense(), 'end': bgm_end()}
    bgm = np.zeros(n, np.float32)
    marks = T.mood + [(T.end + 1.5, None)]
    for (t0, mood), (t1, _) in zip(marks, marks[1:]):
        if mood is None or t1 <= t0:
            continue
        a, b = int(t0 * SR), min(n, int((t1 + 1.5) * SR))
        loop = loops[mood]
        seg = np.resize(loop, b - a).astype(np.float32)
        fade = int(1.5 * SR)
        e = np.ones(b - a, np.float32)
        e[:fade] = np.linspace(0, 1, min(fade, b - a))[:len(e[:fade])]
        if t1 < T.end:
            e[-fade:] = np.linspace(1, 0, fade)
        bgm[a:b] += seg * e
    duck = np.ones(n, np.float32)
    for t0, t1 in T.voice_spans:
        a, b = int(t0 * SR), int(t1 * SR)
        duck[max(0, a - 4000):b + 6000] = 0.55
    k = int(0.25 * SR)
    duck = np.convolve(duck, np.ones(k) / k, mode='same').astype(np.float32)
    fade_end = np.ones(n, np.float32)
    fe = int(3 * SR)
    fade_end[-fe:] = np.linspace(1, 0, fe)
    bgm *= 0.16 * duck * fade_end
    L += bgm
    R += bgm

    peak = max(np.max(np.abs(L)), np.max(np.abs(R)), 1e-6)
    g = min(1.0, 0.92 / peak)
    st = (np.stack([L, R], axis=1) * g * 32767).astype(np.int16)
    with wave.open(out_path, 'wb') as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(st.tobytes())
    return out_path
