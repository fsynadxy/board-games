#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用命令行程序当选手，自动跑完一整局（自包含模式）。

适用场景：
- 所在的 harness 没有子代理工具，但能跑 shell 命令；
- 或者想让不同家的模型对打：每家的命令行工具各当一位选手。

每位选手是一条 shell 命令：从标准输入读提示词，把回复打印到标准输出。
每一手发的都是 engine.py 生成的自包含提示词（规则 + 全部公开记录 + 它自己之前的发言），所以命令不需要记得上下文。

用法：
  python3 engine.py init --dir davinci-match --names 甲,乙            # 先开局，记下 KEY
  python3 arena.py --dir davinci-match --key KEY --cmd-a "<命令A>" --cmd-b "<命令B>"
  python3 engine.py comment ... / reveal ...                          # 跑完后由发牌员收尾

先用假选手演练一遍流程（不调用任何模型）：
  python3 arena.py --dir davinci-match --key KEY --cmd-a "python3 mock_player.py" --cmd-b "python3 mock_player.py"

选手回复不合格（不是 JSON、猜了明牌等）时，会把引擎的报错附在提示词前面让它重答，最多重试 --retries 次。
"""
import argparse
import os
import re
import subprocess
import sys
import time

ENG = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'engine.py')


def eng(a, *args, stdin=None):
    r = subprocess.run([sys.executable, ENG, *args, '--dir', a.dir, '--key', a.key],
                       input=stdin, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def forwarded(out):
    m = re.search(r'═══ 以下原文转发给 .*?═══\n(.*)\n═══ 转发结束 ═══', out, re.S)
    if not m:
        sys.exit('引擎没有给出要转发的内容：\n' + out)
    return m.group(1)


def ask(a, p, text):
    cmd = a.cmd_a if p == 'A' else a.cmd_b
    t0 = time.time()
    try:
        r = subprocess.run(cmd, shell=True, input=text, capture_output=True, text=True, timeout=a.timeout)
    except subprocess.TimeoutExpired:
        return '', f'超时（{a.timeout} 秒）'
    if r.returncode != 0:
        return r.stdout, f'选手命令退出码 {r.returncode}：{r.stderr.strip()[-300:]}'
    return r.stdout, f'{time.time() - t0:.0f} 秒'


def submit(a, sub, p, text):
    """把提示词发给选手、把回复交给引擎；不合格就带着报错重问。"""
    prompt = text
    for attempt in range(a.retries + 1):
        reply, info = ask(a, p, prompt)
        rc, out = eng(a, sub, '--player', p, stdin=reply)
        if rc == 0:
            return out, info
        err = out.strip().splitlines()[-1] if out.strip() else info
        print(f'  ↻ {p} 的回复没被接受（{err}），重问第 {attempt + 1} 次', flush=True)
        prompt = (f'你上一次的回复没有被接受：{err}\n请严格按要求重新回复，只回复一个 JSON 对象。\n\n' + text)
    sys.exit(f'{p} 连续 {a.retries + 1} 次回复都不合格，停在这里。可以手动处理这一手后再重新运行 arena.py 接着跑。')


def status(a):
    rc, out = eng(a, 'status')
    if rc != 0:
        sys.exit(out)
    opened = re.search(r'已开场：([^\s　]*)', out).group(1)
    finals = re.search(r'已交终局感言：([^\s　]*)', out).group(1)
    m = re.search(r'下一手：.*（([AB])，第 (\d+) 手）', out)
    return dict(opened=opened, finals=finals, over='对局结束' in out,
                turn=m.group(1) if m else None, no=int(m.group(2)) if m else None)


def main():
    ap = argparse.ArgumentParser(description='用命令行程序当选手，自动跑完一局达芬奇密码')
    ap.add_argument('--dir', default='davinci-match')
    ap.add_argument('--key', required=True)
    ap.add_argument('--cmd-a', required=True, help='选手 A 的命令：stdin 读提示词，stdout 打印回复')
    ap.add_argument('--cmd-b', required=True, help='选手 B 的命令')
    ap.add_argument('--retries', type=int, default=2)
    ap.add_argument('--timeout', type=int, default=900, help='每次调用选手的超时秒数')
    ap.add_argument('--max-turns', type=int, default=200)
    a = ap.parse_args()

    s = status(a)
    for p in 'AB':                      # 开场（已开过的跳过，支持中断后接着跑）
        if p not in s['opened']:
            rc, out = eng(a, 'prompt', '--player', p, '--full')
            res, info = submit(a, 'open', p, forwarded(out))
            print(f'开场 {p}（{info}）：{res.strip().splitlines()[-1]}', flush=True)
    for _ in range(a.max_turns):
        s = status(a)
        if s['over']:
            break
        p = s['turn']
        rc, out = eng(a, 'start', '--player', p, '--full')
        if rc != 0:
            sys.exit(out)
        res, info = submit(a, 'play', p, forwarded(out))
        print(f'── 第 {s["no"]} 手 · {p}（{info}）', flush=True)
        print('\n'.join(l for l in res.splitlines() if not l.startswith('【发牌员专用')), flush=True)
    else:
        sys.exit(f'超过 {a.max_turns} 手还没结束，停下')
    s = status(a)
    for p in 'AB':                      # 终局感言
        if p not in s['finals']:
            rc, out = eng(a, 'final-prompt', '--player', p, '--full')
            res, info = submit(a, 'final', p, forwarded(out))
            print(f'终局感言 {p}（{info}）：{res.strip()}', flush=True)
    print('对局结束。接下来由发牌员用 comment 写总结，再 reveal 公开种子、导出直播稿。')


if __name__ == '__main__':
    main()
