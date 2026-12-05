#!/usr/bin/env python3
"""引擎自检：随机打 N 局完整对局，检查不崩溃、牌序不变量成立、种子复验通过。改过 engine.py 后跑一下。"""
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
    r = subprocess.run([sys.executable, ENG, *args, '--dir', d] if args[0] != 'verify' else [sys.executable, ENG, *args],
                       input=stdin, capture_output=True, text=True)
    if ok and r.returncode != 0:
        print(r.stdout, r.stderr)
        raise SystemExit(f'引擎报错：{args[0]}')
    return r


def main(n_games=20):
    with tempfile.TemporaryDirectory() as d:
        for g in range(n_games):
            first = random.choice([None, 'A', 'B'])
            extra = ['--first', first] if first else []
            out = run(d, 'init', '--force', '--names', 'X,Y', *extra).stdout
            key = re.search(r'KEY=(\w+)', out).group(1)
            kb = bytes.fromhex(key)
            for p in 'AB':
                run(d, 'prompt', '--key', key, '--player', p)
                run(d, 'open', '--key', key, '--player', p,
                    stdin=json.dumps({'table_talk': 'hi', 'audience_note': 'n', 'next_draw': random.choice(['black', 'white'])}))
            st = engine.load(d, kb)
            p = st['turn']
            run(d, 'start', '--key', key, '--player', p)
            assert run(d, 'play', '--key', key, '--player', p, stdin='{"guesses": []}', ok=False).returncode == 2
            turns = 0
            while True:
                st = engine.load(d, kb)
                if st['winner']:
                    break
                p, o = st['turn'], engine.OPP[st['turn']]
                run(d, 'start', '--key', key, '--player', p)
                st = engine.load(d, kb)
                hid = engine.hidden(st, o)
                plan = [{'target': t, 'number': st['tiles'][t]['n'] if random.random() < 0.6 else random.randint(0, 11)}
                        for t in random.sample(hid, random.randint(1, min(3, len(hid))))]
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
                assert turns < 200
            for p in 'AB':
                run(d, 'final-prompt', '--key', key, '--player', p)
                run(d, 'final', '--key', key, '--player', p, stdin='{"table_talk": "gg", "audience_note": "n"}')
            rv = run(d, 'reveal', '--key', key).stdout
            assert '复验通过' in rv, rv
    print(f'{n_games} 局全部通过')


if __name__ == '__main__':
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 20)
