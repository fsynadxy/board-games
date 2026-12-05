#!/usr/bin/env python3
"""引擎自检。改过 engine.py 后跑一下：python3 scripts/selftest.py [随机局数]

覆盖：随机完整对局（牌序不变量、种子复验）、牌堆摸空后的自翻分支、prompt/start/final-prompt 重复执行不丢事件、
回复里夹文字或草稿时的 JSON 提取、必错猜测（--guard 退回且不改状态；默认照常结算并标 ⚠️）、对局中直播稿不落明文、
系列赛直播稿不互相覆盖、--again / comment / history / live / export、
自包含模式（--full）和 arena.py 用假选手跑完整局。
"""
import json
import os
import random
import re
import subprocess
import sys
import tempfile

ENG = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'engine.py')
sys.path.insert(0, os.path.dirname(ENG))
import engine  # noqa: E402


def run(d, *args, stdin=None, ok=True):
    cmd = [sys.executable, ENG, *args] + ([] if args[0] == 'verify' else ['--dir', d])
    r = subprocess.run(cmd, input=stdin, capture_output=True, text=True)
    if ok and r.returncode != 0:
        print(r.stdout, r.stderr)
        raise SystemExit(f'引擎报错：{args}')
    return r


def forwarded(out):
    m = re.search(r'═══ 以下原文转发给 .*?═══\n(.*)\n═══ 转发结束 ═══', out, re.S)
    assert m, out
    return m.group(1)


def new_game(d, live='live.md', first=None, force=True, guard=False):
    extra = (['--first', first] if first else []) + (['--force'] if force else []) + (['--guard'] if guard else [])
    out = run(d, 'init', '--names', 'X,Y', '--live', live, *extra).stdout
    return re.search(r'KEY=(\w+)', out).group(1)


def open_both(d, key):
    for p in 'AB':
        run(d, 'open', '--key', key, '--player', p,
            stdin=json.dumps({'table_talk': f'hi {p}', 'audience_note': 'n', 'next_draw': random.choice(['black', 'white'])}))


def valid_wrong(st, p, tid):
    actual = st['tiles'][tid]['n']
    opts = [n for n in range(12) if n != actual and not engine.certainly_wrong(st, p, tid, n)]
    return random.choice(opts) if opts else None


def play_out(d, key, kb, mode='random'):
    """打到结束。mode='random' 随机猜；mode='miss' 尽量每手都猜错，用来把牌堆摸空。"""
    turns = 0
    while True:
        st = engine.load(d, kb)
        if st['winner']:
            return st
        p, o = st['turn'], engine.OPP[st['turn']]
        run(d, 'start', '--key', key, '--player', p)
        st = engine.load(d, kb)
        hid = engine.hidden(st, o)
        plan = []
        if mode == 'miss':
            tid = hid[0]
            n = valid_wrong(st, p, tid)
            plan = [{'target': tid, 'number': n if n is not None else st['tiles'][tid]['n']}]
        else:
            for t in random.sample(hid, random.randint(1, min(3, len(hid)))):
                n = st['tiles'][t]['n'] if random.random() < 0.6 else valid_wrong(st, p, t)
                if n is None:
                    n = st['tiles'][t]['n']
                plan.append({'target': t, 'number': n})
            # 同色同数字不能在一个计划里出现两次：去掉冲突项
            seen, clean = set(), []
            for g in plan:
                k = (st['tiles'][g['target']]['c'], g['number'])
                if k not in seen:
                    seen.add(k)
                    clean.append(g)
            plan = clean
        obj = {'guesses': plan, 'table_talk': 't', 'audience_note': 'n', 'next_draw': random.choice(['black', 'white'])}
        if st['pending']['tid'] is None:
            obj['reveal_if_wrong'] = random.choice(engine.hidden(st, p))
        run(d, 'play', '--key', key, '--player', p, stdin=json.dumps(obj))
        st = engine.load(d, kb)
        for q in 'AB':
            ks = [engine.sortkey(st['tiles'][t]) for t in st['rows'][q]]
            assert ks == sorted(ks), (q, st['rows'][q])
        assert len(st['pool']) + len(st['rows']['A']) + len(st['rows']['B']) == 24
        turns += 1
        assert turns < 300


def finish(d, key):
    for p in 'AB':
        a = forwarded(run(d, 'final-prompt', '--key', key, '--player', p).stdout)
        b = forwarded(run(d, 'final-prompt', '--key', key, '--player', p).stdout)
        assert a == b, '重复执行 final-prompt 应原样再打印'
        run(d, 'final', '--key', key, '--player', p, stdin='{"table_talk": "gg", "audience_note": "n"}')
        assert run(d, 'final', '--key', key, '--player', p, stdin='{"table_talk": "x"}', ok=False).returncode == 2
    rv = run(d, 'reveal', '--key', key).stdout
    assert '复验通过' in rv, rv


def scenario_checks(d):
    key = new_game(d, first='A', guard=True)
    kb = bytes.fromhex(key)
    live = engine.load(d, kb)['live']
    # prompt 重复执行不推进游标
    seen0 = engine.load(d, kb)['seen']
    for _ in range(2):
        out = run(d, 'prompt', '--key', key, '--player', 'A').stdout
        assert '你是「X」' in forwarded(out)
    assert engine.load(d, kb)['seen'] == seen0
    assert run(d, 'start', '--key', key, '--player', 'A', ok=False).returncode == 2  # 还没开场
    open_both(d, key)
    # start 重复执行：同样的视图、只摸一次牌
    v1 = forwarded(run(d, 'start', '--key', key, '--player', 'A').stdout)
    v2 = forwarded(run(d, 'start', '--key', key, '--player', 'A').stdout)
    assert v1 == v2 and 'Y 说：「hi B」' in v1
    assert len(engine.load(d, kb)['draws']) == 1
    st = engine.load(d, kb)
    tid = engine.hidden(st, 'B')[0]
    actual = st['tiles'][tid]['n']
    # 必错猜测：自己看得到的同色同数字 → 退回且不改状态
    mine = next(t for t in st['tiles'] if t[0] == 'A' and st['tiles'][t]['c'] == st['tiles'][tid]['c'])
    bad = st['tiles'][mine]['n']
    before = engine.load(d, kb)['events']
    r = run(d, 'play', '--key', key, '--player', 'A', ok=False,
            stdin=json.dumps({'guesses': [{'target': tid, 'number': bad}]}))
    assert r.returncode == 2 and '必错' in r.stdout, r.stdout
    assert engine.load(d, kb)['events'] == before
    # 回复里夹着说明文字、一版草稿和代码块：取最后一个含 guesses 的 JSON
    wrong_n = valid_wrong(st, 'A', tid)
    reply = ('我想了想。草稿：{"guesses": [{"target": "%s", "number": %d}]}\n最终：\n```json\n%s\n```\n以上。'
             % (tid, actual, json.dumps({'guesses': [{'target': tid, 'number': wrong_n}], 'table_talk': '试试',
                                         'audience_note': 'n', 'next_draw': 'white'})))
    out = run(d, 'play', '--key', key, '--player', 'A', stdin=reply).stdout
    assert f'猜 {wrong_n}' in out, out
    # 同一张牌再猜刚被排除的数字 → 必错
    st = engine.load(d, kb)
    assert engine.certainly_wrong(st, 'A', tid, wrong_n), '已排除的数字应判为必错'
    run(d, 'start', '--key', key, '--player', 'B')
    st = engine.load(d, kb)
    r = run(d, 'play', '--key', key, '--player', 'B', ok=False,
            stdin=json.dumps({'guesses': [{'target': engine.hidden(st, 'A')[0], 'number': 99}]}))
    assert r.returncode == 2 and '0–11' in r.stdout
    b_play = {'guesses': [{'target': engine.hidden(st, 'A')[0],
                           'number': valid_wrong(st, 'B', engine.hidden(st, 'A')[0])}], 'next_draw': 'black'}
    run(d, 'play', '--key', key, '--player', 'B', stdin=json.dumps(b_play))
    run(d, 'start', '--key', key, '--player', 'A')
    st = engine.load(d, kb)
    if tid in engine.hidden(st, 'B'):
        r = run(d, 'play', '--key', key, '--player', 'A', ok=False,
                stdin=json.dumps({'guesses': [{'target': tid, 'number': wrong_n}]}))
        assert r.returncode == 2 and '已经被猜错过' in r.stdout, r.stdout
    # 对局中直播稿不落明文；live 能看；export 会警告
    assert not os.path.exists(live)
    assert '第 1 手' in run(d, 'live', '--key', key, '--tail', '6').stdout
    ex = run(d, 'export', '--key', key, '--out', os.path.join(d, 'peek.md')).stdout
    assert '还在进行' in ex
    os.remove(os.path.join(d, 'peek.md'))
    run(d, 'comment', '--key', key, '--text', '插一句')
    assert run(d, 'history', '--key', key, '--player', 'A').stdout.strip()
    assert run(d, 'final', '--key', key, '--player', 'A', stdin='{"table_talk": "x"}', ok=False).returncode == 2
    st = play_out(d, key, kb)
    finish(d, key)
    assert os.path.exists(live) and '插一句' in open(live, encoding='utf-8').read()
    # 系列赛：同名直播稿不会被覆盖
    key2 = new_game(d)
    live2 = engine.load(d, bytes.fromhex(key2))['live']
    assert live2 != live and live2.endswith('-2.md'), live2
    out = run(d, 'prompt', '--key', key2, '--player', 'B', '--again').stdout
    assert '编号从头开始' in forwarded(out)


def blunder_default_check(d):
    """默认（不加 --guard）：必错的猜测照原版规则结算，只标 ⚠️，模板里也不提「会被退回」。"""
    key = new_game(d, live='blunder.md', first='A')
    kb = bytes.fromhex(key)
    assert '会被我退回' not in forwarded(run(d, 'prompt', '--key', key, '--player', 'A').stdout)
    open_both(d, key)
    run(d, 'start', '--key', key, '--player', 'A')
    st = engine.load(d, kb)
    tid = engine.hidden(st, 'B')[0]
    mine = next(t for t in st['tiles'] if t[0] == 'A' and st['tiles'][t]['c'] == st['tiles'][tid]['c'])
    bad = st['tiles'][mine]['n']
    out = run(d, 'play', '--key', key, '--player', 'A', stdin=json.dumps({'guesses': [{'target': tid, 'number': bad}]})).stdout
    assert '必错的一猜' in out and '❌' in out, out
    assert engine.load(d, kb)['turn'] == 'B'
    assert '必错的一猜' in run(d, 'live', '--key', key, '--tail', '2').stdout
    play_out(d, key, kb)
    finish(d, key)


def full_mode_check(d):
    """自包含模式：每份提示词都带规则、全部公开记录、自己之前的发言；重复执行原样再打印。"""
    key = new_game(d, live='full.md', first='A')
    kb = bytes.fromhex(key)
    t = forwarded(run(d, 'prompt', '--key', key, '--player', 'A', '--full').stdout)
    assert '不需要记得之前的对话' in t and '【规则】' in t and '请回复开场 JSON' in t
    assert '之前的对话你都记得' in forwarded(run(d, 'prompt', '--key', key, '--player', 'A').stdout)
    open_both(d, key)
    v1 = forwarded(run(d, 'start', '--key', key, '--player', 'A', '--full').stdout)
    v2 = forwarded(run(d, 'start', '--key', key, '--player', 'A', '--full').stdout)
    assert v1 == v2 and '【到目前为止的公开记录】' in v1 and '【规则】' in v1 and '请回复本回合 JSON' in v1
    assert 'Y 说：「hi B」' in v1 and '【你自己之前的场上发言和观众解说】' in v1
    assert len(engine.load(d, kb)['draws']) == 1
    st = play_out(d, key, kb)
    f1 = forwarded(run(d, 'final-prompt', '--key', key, '--player', 'B', '--full').stdout)
    assert '整局的公开记录' in f1 and '【全部亮牌】' in f1
    assert f1 == forwarded(run(d, 'final-prompt', '--key', key, '--player', 'B', '--full').stdout)
    finish(d, key)


def arena_check(d):
    """arena.py 用假选手跑完整局（假选手会故意交不合格的回复，考验重问）。"""
    key = new_game(d, live='arena.md')
    mock = os.path.join(os.path.dirname(ENG), 'mock_player.py')
    r = subprocess.run([sys.executable, os.path.join(os.path.dirname(ENG), 'arena.py'), '--dir', d, '--key', key,
                        '--cmd-a', f'"{sys.executable}" "{mock}"', '--cmd-b', f'"{sys.executable}" "{mock}"',
                        '--retries', '6'], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    assert '对局结束' in r.stdout
    assert '复验通过' in run(d, 'reveal', '--key', key).stdout


def pool_empty_check(d):
    """一直猜错，把牌堆摸空，走「猜错自翻」分支。"""
    key = new_game(d, live='empty.md')
    kb = bytes.fromhex(key)
    open_both(d, key)
    st = play_out(d, key, kb, mode='miss')
    kinds = {e['type'] for e in st['events']}
    assert 'nodraw' in kinds and 'selfreveal' in kinds, kinds
    finish(d, key)


def main(n_games=15):
    with tempfile.TemporaryDirectory() as d:
        scenario_checks(d)
        blunder_default_check(d)
        full_mode_check(d)
        arena_check(d)
        pool_empty_check(d)
        for i in range(n_games):
            key = new_game(d, live=f'r{i}.md', first=random.choice([None, 'A', 'B']))
            kb = bytes.fromhex(key)
            open_both(d, key)
            play_out(d, key, kb)
            finish(d, key)
    print(f'场景检查（--guard 退回 / 默认标记必错）、自包含模式、arena.py 跑局、牌堆摸空分支、{n_games} 局随机对局：全部通过')


if __name__ == '__main__':
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 15)
