# -*- coding: utf-8 -*-
"""把剧本里所有台词合成语音，缓存在 build/voice/。"""
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tools'))
from script import SCRIPT  # noqa: E402

VOICE = {'A': ('huayan', 1.0), 'B': ('melo', 1.0)}
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'build', 'voice')

DIGITS = '零一二三四五六七八九'


def num_zh(n):
    n = int(n)
    if n < 10:
        return DIGITS[n]
    if n < 20:
        return '十' + (DIGITS[n % 10] if n % 10 else '')
    return DIGITS[n // 10] + '十' + (DIGITS[n % 10] if n % 10 else '')


def tts_text(text):
    t = text.replace('Claudette', '克劳黛特').replace('Clau', '克劳')
    t = re.sub(r'\d+', lambda m: num_zh(m.group(0)), t)
    t = re.sub(r'[「」『』“”]', '', t)
    t = t.replace('～', '').replace('……', '，').replace('—', '，')
    t = re.sub(r'^[，。、！？\s]+', '', t)
    return t


def lines():
    for c in SCRIPT:
        if c['k'] in ('say', 'think'):
            yield c
        if c['k'] == 'rps':
            # 「石头剪刀布」两人一起喊
            yield dict(k='say', who='A', text='石头、剪刀、布！', tts=None)
            yield dict(k='say', who='B', text='石头、剪刀、布！', tts=None)


def key(c):
    voice, speed = VOICE[c['who']]
    text = c.get('tts') or tts_text(c['text'])
    if c.get('wav'):   # 手工处理过的固定音频
        return voice, speed, text, os.path.join(os.path.dirname(OUT), '..', c['wav'])
    h = hashlib.sha1(f'{voice}|{speed}|{text}'.encode()).hexdigest()[:16]
    return voice, speed, text, os.path.join(OUT, f'{c["who"]}_{h}.wav')


def main():
    import tts
    os.makedirs(OUT, exist_ok=True)
    report = []
    for c in lines():
        voice, speed, text, path = key(c)
        if not os.path.exists(path):
            s, sr = tts.synth(voice, text, speed)
            tts.save_wav(path, s, sr)
        import wave
        with wave.open(path) as w:
            dur = w.getnframes() / w.getframerate()
        report.append((c['who'], round(dur, 2), round(len(text) / max(dur, 0.01), 1), text))
    for r in report:
        print(*r)
    print('lines', len(report), 'total voice seconds', round(sum(r[1] for r in report), 1))


if __name__ == '__main__':
    main()
