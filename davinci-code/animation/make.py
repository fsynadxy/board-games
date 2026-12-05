# -*- coding: utf-8 -*-
"""一键生成《达芬奇密码 · 姐妹对决》动画。

python3 make.py                 # 全片
python3 make.py --preview 12 85 # 只渲染这些秒数的单帧到 build/preview/
python3 make.py --range 0 30    # 只渲染一段（带声音）
"""
import argparse
import multiprocessing as mp
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from build_voice import key  # noqa: E402
from engine import audio  # noqa: E402
from engine.render import Renderer  # noqa: E402
from engine.timeline import FPS, H, NAMES, W, build  # noqa: E402
from script import SCRIPT  # noqa: E402

BUILD = os.path.join(HERE, 'build')
T = None
R = None


def voice_path(c):
    return os.path.abspath(key(c)[3])


def fmt(t):
    return f'{int(t // 60):02d}:{t % 60:05.2f}'


def storyboard(T, path):
    rows = sorted([(t, '章', x) for t, x in T.chapters] + [(t, '', x) for t, x in T.log])
    with open(path, 'w', encoding='utf-8') as f:
        f.write('# 《达芬奇密码 · 姐妹对决》分镜表\n\n')
        f.write(f'全片 {fmt(T.end)}，{W}×{H}，{FPS} fps。时间码由配音长度自动排出。\n\n')
        f.write('## 设计说明\n\n'
                '- **人物**：Clau 是姐姐（华燕配音，温柔坦诚、好奇有分寸），Claudette 是妹妹（Melo 配音，直率淡定、有点执拗），立绘上姐姐更高。\n'
                '- **三种说话方式**：白色气泡是说出口的话，对手听得见；云朵气泡加混响是心声，只有观众听得见；底部深色条是发牌员给观众的字幕。\n'
                '- **视角**：第一、二局是上帝视角，暗牌也显示数字，只是颜色浅；翻开的牌加金边。决胜局是隐藏视角，背景变暗，暗牌只看得到牌背，最后统一亮牌。\n'
                '- **局内小剧情**：每局都有一个「读对手报出的数字」的反转。第一局 Clau 从「猜我是 8」读出对手没有黑8；第二局 Claudette 把刚摸到的黑9 当陷阱，'
                '又反过来读 Clau 报的 5；决胜局 Clau 读的是一句话「两张确定的」，最后被一张白10 收尾。\n'
                '- **幕间**：开场由 Clau 提议下棋，猜拳也由她提议。四拳四平之后，Claudette 提议抛硬币。尾声 Claudette 第一次叫了「姐姐」。\n\n')
        f.write('## 逐条分镜\n\n| 时间 | 内容 |\n|---|---|\n')
        for t, kind, x in rows:
            x = x.replace('|', '｜')
            f.write(f'| {fmt(t)} | ' + (f'**▍{x}**' if kind == '章' else x) + ' |\n')


def init():
    global T, R
    T = build(SCRIPT, voice_path)
    R = Renderer(T)


def render_chunk(args):
    f0, f1, out = args
    cmd = ['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}',
           '-r', str(FPS), '-i', '-', '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-threads', '2',
           '-pix_fmt', 'yuv420p', out]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for fi in range(f0, f1):
        p.stdin.write(R.frame(fi / FPS).tobytes())
    p.stdin.close()
    p.wait()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--preview', nargs='*', type=float)
    ap.add_argument('--range', nargs=2, type=float)
    ap.add_argument('--jobs', type=int, default=4)
    ap.add_argument('--audio-only', action='store_true', help='只重做音轨，沿用已渲染的画面')
    ap.add_argument('--out', default=os.path.join(HERE, 'output', '达芬奇密码_姐妹对决.mp4'))
    a = ap.parse_args()
    os.makedirs(BUILD, exist_ok=True)
    init()
    print(f'时间轴：{fmt(T.end)}，overlay {len(T.overlays)} 个，音频事件 {len(T.audio)} 个')
    storyboard(T, os.path.join(HERE, 'storyboard.md'))
    if a.preview is not None:
        os.makedirs(os.path.join(BUILD, 'preview'), exist_ok=True)
        for s in a.preview:
            t0 = time.time()
            im = R.frame(s)
            p = os.path.join(BUILD, 'preview', f'f_{s:07.2f}.png')
            im.save(p)
            print(p, f'{(time.time() - t0) * 1000:.0f}ms')
        return
    t_start, t_end = (a.range if a.range else (0, T.end))
    f0, f1 = int(t_start * FPS), int(t_end * FPS)
    t0 = time.time()
    wav = os.path.join(BUILD, 'mix.wav')
    audio.mix(T, wav)
    print(f'混音完成 {time.time() - t0:.1f}s')
    lst = os.path.join(BUILD, 'segs.txt')
    if a.audio_only:
        mux(lst, wav, t_start, t_end, a.out)
        return
    n = f1 - f0
    chunks = []
    per = (n + a.jobs - 1) // a.jobs
    for i in range(a.jobs):
        s, e = f0 + i * per, min(f1, f0 + (i + 1) * per)
        if s < e:
            chunks.append((s, e, os.path.join(BUILD, f'seg_{i}.mp4')))
    t0 = time.time()
    with mp.get_context('fork').Pool(len(chunks)) as pool:
        segs = pool.map(render_chunk, chunks)
    print(f'渲染 {n} 帧用时 {time.time() - t0:.1f}s')
    with open(lst, 'w') as f:
        for s in segs:
            f.write(f"file '{s}'\n")
    mux(lst, wav, t_start, t_end, a.out)


def mux(lst, wav, t_start, t_end, out):
    os.makedirs(os.path.dirname(out), exist_ok=True)
    # 响度标准化到 -16 LUFS（手机外放也听得清）
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', lst,
                    '-ss', f'{t_start:.3f}', '-t', f'{t_end - t_start:.3f}', '-i', wav,
                    '-map', '0:v', '-map', '1:a', '-c:v', 'copy',
                    '-af', 'loudnorm=I=-16:TP=-1.5:LRA=11', '-ar', '44100', '-c:a', 'aac', '-b:a', '192k',
                    '-shortest', '-movflags', '+faststart', out], check=True)
    print('输出：', out)


if __name__ == '__main__':
    main()
