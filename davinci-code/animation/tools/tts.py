"""用 sherpa-onnx 合成台词：Clau = 华燕（piper zh_CN-huayan），Claudette = Melo（MeloTTS 中英）。"""
import os
import sys
import wave

import numpy as np
import sherpa_onnx

V = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'voices')


def _huayan():
    d = os.path.join(V, 'vits-piper-zh_CN-huayan-medium')
    return sherpa_onnx.OfflineTtsConfig(
        model=sherpa_onnx.OfflineTtsModelConfig(
            vits=sherpa_onnx.OfflineTtsVitsModelConfig(
                model=f'{d}/zh_CN-huayan-medium.onnx', tokens=f'{d}/tokens.txt',
                data_dir=f'{d}/espeak-ng-data'),
            provider='cpu', num_threads=4),
        max_num_sentences=1)


def _melo():
    d = os.path.join(V, 'vits-melo-tts-zh_en')
    return sherpa_onnx.OfflineTtsConfig(
        model=sherpa_onnx.OfflineTtsModelConfig(
            vits=sherpa_onnx.OfflineTtsVitsModelConfig(
                model=f'{d}/model.onnx', lexicon=f'{d}/lexicon.txt', tokens=f'{d}/tokens.txt',
                dict_dir=f'{d}/dict'),
            provider='cpu', num_threads=4),
        rule_fsts=','.join(f'{d}/{x}' for x in ('phone.fst', 'date.fst', 'number.fst', 'new_heteronym.fst')),
        max_num_sentences=1)


_cache = {}


def engine(voice):
    if voice not in _cache:
        _cache[voice] = sherpa_onnx.OfflineTts({'huayan': _huayan, 'melo': _melo}[voice]())
    return _cache[voice]


def synth(voice, text, speed=1.0):
    a = engine(voice).generate(text, sid=0, speed=speed)
    return np.asarray(a.samples, dtype=np.float32), a.sample_rate


def save_wav(path, samples, sr):
    pcm = np.clip(samples, -1, 1)
    pcm = (pcm * 32767).astype(np.int16)
    with wave.open(path, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


if __name__ == '__main__':
    voice, text, out = sys.argv[1], sys.argv[2], sys.argv[3]
    s, sr = synth(voice, text)
    save_wav(out, s, sr)
    print(f'{out}: {len(s) / sr:.2f}s @ {sr}Hz')
