# -*- coding: utf-8 -*-
"""语音质检：用转写模型听每一句，念得不像的就重新合成（最多 5 次，留最好的一版）。"""
import concurrent.futures as cf
import difflib
import json
import os
import re
import subprocess
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'tools'))
sys.path.insert(0, HERE)
import tts  # noqa: E402
from build_voice import VOICE, key, lines  # noqa: E402

URL = 'https://opencode.ai/inference/openai/v1/audio/transcriptions'
lock = threading.Lock()   # sherpa 引擎不要并发调用


def norm(s):
    return re.sub(r'[^一-鿿0-9a-zA-Z]', '', s)


def transcribe(path):
    out = subprocess.run(['curl', '-s', '-m', '60', URL, '-H', 'Authorization: Bearer dummy',
                          '-H', 'User-Agent: ai-sdk/openai', '-F', 'model=gpt-transcribe',
                          '-F', 'language=zh', '-F', f'file=@{path}'], capture_output=True, text=True).stdout
    try:
        return json.loads(out)['text']
    except Exception:
        return ''


def py(s):
    from pypinyin import lazy_pinyin
    return lazy_pinyin(norm(s))


def score(text, heard):
    """按无声调拼音比较：同音字（她/他、十/石）不算错。"""
    return difflib.SequenceMatcher(None, py(text), py(heard)).ratio()


def check(c):
    voice, speed, text, path = key(c)
    if c.get('wav'):
        return c['who'], 1.0, text, '(固定音频)', 0
    heard = transcribe(path)
    best = (score(text, heard), heard)
    tries = 0
    while best[0] < 0.8 and tries < 6:
        tries += 1
        tmp = path + f'.try{tries}.wav'
        with lock:
            s, sr = tts.synth(voice, text, speed)
        tts.save_wav(tmp, s, sr)
        h = transcribe(tmp)
        sc = score(text, h)
        if sc > best[0]:
            best = (sc, h)
            os.replace(tmp, path)
        else:
            os.remove(tmp)
    return c['who'], round(best[0], 2), text, best[1], tries


def main():
    only = sys.argv[1] if len(sys.argv) > 1 else None
    todo = [c for c in lines() if only is None or c['who'] == only]
    seen, uniq = set(), []
    for c in todo:
        k = key(c)[3]
        if k not in seen:
            seen.add(k)
            uniq.append(c)
    with cf.ThreadPoolExecutor(4) as ex:
        res = list(ex.map(check, uniq))
    bad = 0
    for who, sc, text, heard, tries in res:
        flag = '  ' if sc >= 0.8 else '⚠️'
        bad += sc < 0.8
        if sc < 0.95 or tries:
            print(f'{flag}{who} {sc} 重合成{tries}次 | {text} | 听成：{heard}')
    print(f'共 {len(res)} 句，仍低于 0.8 的 {bad} 句')


if __name__ == '__main__':
    main()
