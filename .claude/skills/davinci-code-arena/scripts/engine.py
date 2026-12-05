#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""达芬奇密码 · AI 对局发牌引擎（两人局，24 张，无百搭）

发牌员（Claude）用它发牌、生成各方视图、判定猜牌、写观众直播稿。
- 对局状态加密存在 <dir>/state.bin；密钥只在 init 时打印一次，之后每条命令用 --key 传入，不落盘。
- 洗牌完全由随机种子决定：开局公布种子的 SHA-256，终局公布种子，reveal 会自动按种子复算核对。
- 直播稿（上帝视角，含选手写给观众的解说）写在 <dir>/<live>。

常用命令（除 init / verify 外都要 --key）：
  init     --names 甲,乙 [--persona-a ..] [--persona-b ..] [--first A|B] [--title ..] [--live ..] [--force]
  prompt   --player A [--again]     给选手的开局消息（--again：同一位选手的下一局）
  open     --player A  < JSON       记录开场发言
  start    --player A               回合开始：摸牌并打印该选手视图（原样转发给选手）
  play     --player A  < JSON       结算这一手
  status                            上帝视角局面 + 轮到谁 / 是否结束
  comment  --text ..                发牌员插话写进直播稿
  final-prompt --player A           终局消息（原样转发给选手）
  final    --player A  < JSON       记录终局感言
  reveal                            公开种子并自动复验
  history  --player A               该选手视角的完整公开记录
  verify   --seed S [--first A|B]   独立复算开局与牌堆顺序
"""
import argparse
import hashlib
import hmac
import json
import os
import random
import re
import secrets
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, '..', 'references', 'player_prompt.md')
OPP = {'A': 'B', 'B': 'A'}
CN = {'black': '黑', 'white': '白'}
COLORS = ('black', 'white')


def die(msg, code=2):
    print('❌ ' + msg)
    sys.exit(code)


# ───────────────────────── 加密存储 ─────────────────────────
def _stream(key, nonce, n):
    out = bytearray()
    ctr = 0
    while len(out) < n:
        out += hashlib.sha256(key + nonce + ctr.to_bytes(8, 'big')).digest()
        ctr += 1
    return bytes(out[:n])


def state_path(d):
    return os.path.join(d, 'state.bin')


def save(d, st, key):
    data = json.dumps(st, ensure_ascii=False).encode('utf-8')
    nonce = os.urandom(16)
    ct = bytes(x ^ y for x, y in zip(data, _stream(key, nonce, len(data))))
    tag = hmac.new(key, nonce + ct, 'sha256').digest()
    tmp = state_path(d) + '.tmp'
    with open(tmp, 'wb') as f:
        f.write(nonce + tag + ct)
    os.replace(tmp, state_path(d))


def load(d, key):
    if not os.path.exists(state_path(d)):
        die(f'{d} 里还没有对局，先 init')
    with open(state_path(d), 'rb') as f:
        raw = f.read()
    nonce, tag, ct = raw[:16], raw[16:48], raw[48:]
    if not hmac.compare_digest(tag, hmac.new(key, nonce + ct, 'sha256').digest()):
        die('密钥不对，或状态文件被改动过')
    data = bytes(x ^ y for x, y in zip(ct, _stream(key, nonce, len(ct))))
    return json.loads(data.decode('utf-8'))


# ───────────────────────── 牌与局面 ─────────────────────────
def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def sortkey(t):
    return (t['n'], 0 if t['c'] == 'black' else 1)


def make_deal(seed, first=None):
    """first 不给时由种子随机决定（相当于掷硬币）；给了就按约定，例如上局输家先手。"""
    rng = random.Random(seed)
    deck = [{'c': c, 'n': n} for c in COLORS for n in range(12)]
    rng.shuffle(deck)
    drawn = rng.choice(['A', 'B'])
    hands = {'A': deck[0:8:2], 'B': deck[1:8:2]}
    return deck[8:], hands, first or drawn


def tname(st, tid):
    t = st['tiles'][tid]
    return f"{CN[t['c']]}{t['n']}"


def hidden(st, p):
    return [tid for tid in st['rows'][p] if not st['tiles'][tid]['rev']]


def pool_count(st):
    b = sum(1 for t in st['pool'] if t['c'] == 'black')
    return b, len(st['pool']) - b


def slot(st, p, tile):
    row = st['rows'][p]
    k = sortkey(tile)
    i = 0
    while i < len(row) and sortkey(st['tiles'][row[i]]) < k:
        i += 1
    return i


def where(row, i):
    if len(row) == 1:
        return '（唯一一张）'
    if i == 0:
        return f'最左边（{row[1]} 的左侧）'
    if i == len(row) - 1:
        return f'最右边（{row[-2]} 的右侧）'
    return f'{row[i - 1]} 与 {row[i + 1]} 之间'


def own_row(st, p):
    parts = []
    for tid in st['rows'][p]:
        t = st['tiles'][tid]
        s = f"{tid} {CN[t['c']]}{t['n']}【{'明' if t['rev'] else '暗'}】"
        w = st['wrong'].get(tid)
        if w and not t['rev']:
            s += f"（对手猜错过：{'、'.join(map(str, w))}）"
        parts.append(s)
    return ' | '.join(parts)


def opp_row(st, p):
    parts = []
    for tid in st['rows'][p]:
        t = st['tiles'][tid]
        if t['rev']:
            s = f"{tid} {CN[t['c']]}{t['n']}【明】"
        else:
            s = f"{tid} {CN[t['c']]}?【暗】"
            w = st['wrong'].get(tid)
            if w:
                s += f"（已排除：{'、'.join(map(str, w))}）"
        parts.append(s)
    return ' | '.join(parts)


def god_row(st, p):
    out = []
    for tid in st['rows'][p]:
        nm = tname(st, tid)
        out.append(f'{tid}:〔{nm}〕' if st['tiles'][tid]['rev'] else f'{tid}:{nm}')
    return ' '.join(out)


def board_line(st):
    b, w = pool_count(st)
    N = st['names']
    return (f"**局面**　{N['A']}（暗 {len(hidden(st, 'A'))}）`{god_row(st, 'A')}`　｜　"
            f"{N['B']}（暗 {len(hidden(st, 'B'))}）`{god_row(st, 'B')}`　｜　牌堆 黑{b} 白{w}")


# ───────────────────────── 公开记录与视图 ─────────────────────────
def fmt_event(st, e, v):
    N = st['names']
    p = e['p']
    who = '你' if p == v else N[p] + ' '
    k = e['type']
    if k == 'talk':
        return None if p == v else f'{N[p]} 说：「{e["text"]}」'
    if k == 'draw':
        return f'{who}摸了一张{CN[e["c"]]}牌'
    if k == 'nodraw':
        return f'牌堆已空，{who}本回合不摸牌'
    if k == 'guess':
        tgt = e['target']
        owner = '你的 ' if tgt[0] == v else f' {N[tgt[0]]} 的 '
        res = '猜中，翻开！' if e['ok'] else '猜错'
        return f'{who}猜{owner}{tgt} 是 {e["num"]} → {res}'
    if k == 'place':
        if e['rev']:
            desc = f'明插（翻开），是 {e["name"]}'
        elif p == v:
            desc = f'暗插（{e["name"]}）'
        else:
            desc = f'暗插（{CN[e["c"]]}牌）'
        return f'{who}的新牌 {e["tid"]} {desc}，位置：{e["pos"]}'
    if k == 'selfreveal':
        return f'{who}猜错且牌堆已空，自己翻开了 {e["tid"]}：{e["name"]}'
    if k == 'win':
        return f'🏆 {N[p]} 获胜！'
    return None


def new_events(st, v):
    lines = [fmt_event(st, e, v) for e in st['events'][st['seen'][v]:]]
    st['seen'][v] = len(st['events'])
    return [x for x in lines if x]


def board_view(st, v):
    o = OPP[v]
    N = st['names']
    b, w = pool_count(st)
    return [
        '【当前局面】',
        f'牌堆剩余：黑 {b} 张，白 {w} 张',
        f'你的牌（左→右，暗牌 {len(hidden(st, v))} 张）：' + own_row(st, v),
        f'{N[o]} 的牌（左→右，暗牌 {len(hidden(st, o))} 张）：' + opp_row(st, o),
    ]


def view(st, v, opening=False):
    N = st['names']
    L = []
    if opening:
        L.append(f'━━ {st["title"]} · 开局 · 你是 {N[v]}（编号 {v}）━━')
        L.append(f'先手：{N[st["first"]]}' + ('（就是你）' if st['first'] == v else ''))
    else:
        L.append(f'━━ {st["title"]} · 第 {st["turn_no"]} 手 · 轮到你（{N[v]}，编号 {v}）━━')
    new = new_events(st, v)
    if new:
        L.append('【上次以来发生的事】')
        L += ['- ' + x for x in new]
    L += board_view(st, v)
    if opening:
        L.append('请只回复开场 JSON。')
    else:
        tid = st['pending']['tid']
        if tid:
            t = st['tiles'][tid]
            i = slot(st, v, t)
            row = st['rows'][v][:i] + [tid] + st['rows'][v][i:]
            L.append(f'【你本回合摸到】{tid}：{CN[t["c"]]}{t["n"]}。它的位置将是 {where(row, i)}——'
                     f'你猜中后停手则暗插，猜错则明插。')
        else:
            L.append('【牌堆已空】本回合不摸牌。若猜错，你必须翻开一张自己的暗牌：请在 reveal_if_wrong 里指定。')
        L.append('请只回复本回合 JSON。')
    return '\n'.join(L)


# ───────────────────────── 输入输出 ─────────────────────────
def read_json():
    raw = sys.stdin.read()
    m = re.search(r'\{.*\}', raw, re.S)
    if not m:
        die('没找到 JSON：请让选手只回复一个 JSON 对象')
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError as ex:
        die(f'JSON 解析失败：{ex}')


def text_field(obj, k):
    v = obj.get(k) or ''
    return str(v).strip()


def append_live(st, text):
    with open(st['live'], 'a', encoding='utf-8') as f:
        f.write(text.rstrip('\n') + '\n\n')


# ───────────────────────── 子命令 ─────────────────────────
def cmd_init(a):
    os.makedirs(a.dir, exist_ok=True)
    if os.path.exists(state_path(a.dir)) and not a.force:
        die(f'{a.dir} 里已经有一局了；开新的一局请加 --force（或换一个 --dir）')
    names = [x.strip() for x in a.names.split(',')]
    if len(names) != 2 or not all(names) or names[0] == names[1]:
        die('--names 需要两个不同的名字，用逗号分隔，例如 --names 甲,乙')
    key_hex = secrets.token_hex(16)
    seed = secrets.token_hex(16)
    pool, hands, first = make_deal(seed, a.first)
    live = os.path.join(a.dir, a.live)
    st = {'seed': seed, 'seed_hash': sha(seed), 'first_fixed': a.first, 'pool': pool, 'tiles': {}, 'rows': {},
          'counter': {}, 'first': first, 'turn': first, 'turn_no': 1, 'pending': None,
          'pref': {'A': None, 'B': None}, 'wrong': {}, 'events': [], 'seen': {'A': 0, 'B': 0},
          'turns': [], 'winner': None, 'opened': [], 'names': {'A': names[0], 'B': names[1]},
          'personas': {'A': a.persona_a or '', 'B': a.persona_b or ''}, 'title': a.title, 'live': live,
          'draws': []}
    for p in 'AB':
        st['rows'][p] = []
        for i, t in enumerate(sorted(hands[p], key=sortkey), 1):
            tid = f'{p}{i}'
            st['tiles'][tid] = {'c': t['c'], 'n': t['n'], 'rev': False}
            st['rows'][p].append(tid)
        st['counter'][p] = 4
    save(a.dir, st, bytes.fromhex(key_hex))
    N = st['names']
    b, w = pool_count(st)

    def who(p):
        per = st['personas'][p]
        return f"**{N[p]}**（编号 {p}{'，' + per if per else ''}）"

    with open(live, 'w', encoding='utf-8') as f:
        f.write(f'# 达芬奇密码 · {a.title}：{N["A"]} vs {N["B"]}\n\n')
    append_live(st,
                f"- 发牌员：Claude（胜负由规则引擎判定）\n"
                f"- 选手：{who('A')} vs {who('B')}\n"
                f"- 洗牌种子的 SHA-256（终局公布种子，可复验）：`{st['seed_hash']}`\n"
                f"- 先手：**{N[first]}**{'（按约定指定）' if a.first else '（由种子随机决定）'}\n"
                f"- 记号：`A1:黑2` 是暗牌，`A1:〔黑2〕` 是已翻开的牌；💬 场上发言（对手能看到），"
                f"🎙️ 选手写给观众的解说（对手看不到），🃏 发牌员插话。\n\n"
                f"## 起手牌（上帝视角）\n\n"
                f"- {N['A']}：`{god_row(st, 'A')}`\n"
                f"- {N['B']}：`{god_row(st, 'B')}`\n"
                f"- 牌堆：黑 {b} 张，白 {w} 张\n\n"
                f"## 开场")
    print(f'KEY={key_hex}')
    print(f'种子哈希：{st["seed_hash"]}')
    print(f'先手：{N[first]}（{first}）')
    print(f'{N["A"]}（A）：{god_row(st, "A")}')
    print(f'{N["B"]}（B）：{god_row(st, "B")}')
    print(f'直播稿：{live}')


def cmd_prompt(a, key):
    st = load(a.dir, key)
    p = a.player
    N = st['names']
    v = view(st, p, opening=True)
    save(a.dir, st, key)
    if a.again:
        print(f'{st["title"]}开始！规则和回复格式与之前完全相同。重新洗牌发牌，编号从头开始'
              f'（你仍是 {p}，你的牌是 {p}1、{p}2……；与之前同名编号无关）。之前对局的经验你可以随便用。\n')
        print('请先回复开场 JSON：{"table_talk": "开场白", "audience_note": "你对开局局面的判断", '
              '"next_draw": "black 或 white"}\n')
        print(v)
        return
    tpl = open(TEMPLATE, encoding='utf-8').read()
    tpl = tpl.split('<!-- TEMPLATE START -->', 1)[1]
    per = st['personas'][p]
    repl = {
        '<<NAME>>': N[p], '<<OPP>>': N[OPP[p]], '<<ME>>': p, '<<OPPID>>': OPP[p],
        '<<PERSONA>>': (f'【你的人设】\n{per}。人设只影响你说话的语气，策略完全由你自己决定，请认真地想赢。\n'
                        if per else '【目标】\n请认真地想赢。\n'),
        '<<VIEW>>': v,
    }
    for k_, v_ in repl.items():
        tpl = tpl.replace(k_, v_)
    print(tpl.strip())


def cmd_open(a, key):
    st = load(a.dir, key)
    p = a.player
    N = st['names']
    if p in st['opened']:
        die(f'{N[p]} 已经开过场了')
    obj = read_json()
    nd = text_field(obj, 'next_draw').lower()
    if nd not in COLORS:
        die('next_draw 必须是 black 或 white')
    talk, note = text_field(obj, 'table_talk'), text_field(obj, 'audience_note')
    st['pref'][p] = nd
    st['opened'].append(p)
    if talk:
        st['events'].append({'type': 'talk', 'p': p, 'text': talk})
    st['turns'].append({'turn': 0, 'p': p, 'talk': talk, 'note': note, 'next_draw': nd})
    save(a.dir, st, key)
    append_live(st, f'### 开场 · {N[p]}\n\n💬 「{talk}」\n\n🎙️ {note}\n\n（第一回合想摸：{CN[nd]}牌）')
    print(f'✅ {N[p]} 开场已记录，第一回合摸 {CN[nd]}牌')


def cmd_start(a, key):
    st = load(a.dir, key)
    p = a.player
    N = st['names']
    if st['winner']:
        die(f'对局已结束，{N[st["winner"]]} 获胜')
    if st['turn'] != p:
        die(f'现在轮到 {N[st["turn"]]}（{st["turn"]}）')
    if p not in st['opened']:
        die(f'{N[p]} 还没有开场：先把 prompt 发给它，再用 open 记录它的开场 JSON')
    if not st['pending'] or st['pending']['turn'] != st['turn_no']:
        color = st['pref'][p] or 'black'
        pool = st['pool']
        idx = next((i for i, t in enumerate(pool) if t['c'] == color), None)
        if idx is None and pool:
            idx = 0
        if idx is None:
            st['pending'] = {'turn': st['turn_no'], 'tid': None}
            st['events'].append({'type': 'nodraw', 'p': p})
        else:
            t = pool.pop(idx)
            st['counter'][p] += 1
            tid = f'{p}{st["counter"][p]}'
            st['tiles'][tid] = {'c': t['c'], 'n': t['n'], 'rev': False}
            st['pending'] = {'turn': st['turn_no'], 'tid': tid, 'wanted': color}
            st['events'].append({'type': 'draw', 'p': p, 'c': t['c']})
            st['draws'].append({'p': p, 'wanted': color, 'c': t['c'], 'n': t['n']})
    print(view(st, p))
    save(a.dir, st, key)


def cmd_play(a, key):
    st = load(a.dir, key)
    p, o = a.player, OPP[a.player]
    N = st['names']
    if st['winner']:
        die('对局已结束')
    if st['turn'] != p:
        die(f'现在轮到 {N[st["turn"]]}（{st["turn"]}）')
    pend = st['pending']
    if not pend or pend['turn'] != st['turn_no']:
        die('这一手还没 start（还没摸牌）')
    obj = read_json()

    # ---- 校验：不通过就不改任何状态，把报错原样转给选手让它重交 ----
    gs = obj.get('guesses')
    if not isinstance(gs, list) or not gs:
        die('guesses 必须是非空列表，例如 [{"target": "B3", "number": 5}]')
    plan, seen = [], set()
    for g in gs:
        if not isinstance(g, dict):
            die('guesses 里每一项都要是 {"target": ..., "number": ...}')
        tid = str(g.get('target', '')).strip().upper()
        if tid not in st['rows'][o]:
            die(f'{tid} 不是对手（{o}）牌列里的牌')
        if st['tiles'][tid]['rev']:
            die(f'{tid} 已经是明牌了，不能再猜')
        if tid in seen:
            die(f'{tid} 在计划里出现了两次')
        try:
            num = int(g.get('number'))
        except (TypeError, ValueError):
            die(f'{tid} 的 number 不是整数')
        if not 0 <= num <= 11:
            die(f'{tid} 的 number 必须在 0–11 之间')
        seen.add(tid)
        plan.append((tid, num))
    riw = None
    if pend['tid'] is None:
        riw = str(obj.get('reveal_if_wrong', '')).strip().upper()
        if riw not in hidden(st, p):
            die('牌堆已空：reveal_if_wrong 必须是你自己的一张暗牌')
    nd = text_field(obj, 'next_draw').lower()
    if nd and nd not in COLORS:
        die('next_draw 必须是 black 或 white')
    if not nd:
        nd = st['pref'][p]
    talk, note = text_field(obj, 'table_talk'), text_field(obj, 'audience_note')

    # ---- 结算 ----
    n = st['turn_no']
    rec = {'turn': n, 'p': p, 'drawn': pend['tid'], 'plan': plan, 'talk': talk, 'note': note,
           'next_draw': nd, 'results': []}
    if talk:
        st['events'].append({'type': 'talk', 'p': p, 'text': talk})
    wrong = False
    done = 0
    for tid, num in plan:
        t = st['tiles'][tid]
        ok = t['n'] == num
        done += 1
        st['events'].append({'type': 'guess', 'p': p, 'target': tid, 'num': num, 'ok': ok})
        rec['results'].append({'target': tid, 'num': num, 'actual': t['n'], 'ok': ok})
        if ok:
            t['rev'] = True
            if not hidden(st, o):
                st['winner'] = p
                break
        else:
            st['wrong'].setdefault(tid, []).append(num)
            wrong = True
            break
    skipped = plan[done:]
    placed = None
    if pend['tid']:
        tid = pend['tid']
        t = st['tiles'][tid]
        if wrong:
            t['rev'] = True
        i = slot(st, p, t)
        st['rows'][p].insert(i, tid)
        pos = where(st['rows'][p], i)
        st['events'].append({'type': 'place', 'p': p, 'tid': tid, 'c': t['c'], 'name': tname(st, tid),
                             'rev': t['rev'], 'pos': pos})
        placed = (tid, t['rev'], pos)
    elif wrong:
        st['tiles'][riw]['rev'] = True
        st['events'].append({'type': 'selfreveal', 'p': p, 'tid': riw, 'name': tname(st, riw)})
    if not st['winner'] and not hidden(st, p):
        st['winner'] = o
    if st['winner']:
        st['events'].append({'type': 'win', 'p': st['winner']})
    else:
        st['turn'] = o
        st['turn_no'] += 1
    st['pending'] = None
    if nd:
        st['pref'][p] = nd
    st['turns'].append(rec)
    save(a.dir, st, key)

    L = [f'### 第 {n} 手 · {N[p]}', '']
    if pend['tid']:
        want = pend.get('wanted')
        got = st['tiles'][pend['tid']]['c']
        extra = '' if want == got else f'（想摸{CN[want]}牌但已摸完）'
        L.append(f'- 摸牌：{pend["tid"]} {tname(st, pend["tid"])}{extra}')
    else:
        L.append('- 牌堆已空，不摸牌')
    L += ['', f'💬 「{talk}」', '', f'🎙️ {note}', '']
    for r in rec['results']:
        mark = '✅ 猜中' if r['ok'] else f'❌ 猜错（实际是 {r["actual"]}）'
        L.append(f'- 猜 {r["target"]}（{CN[st["tiles"][r["target"]]["c"]]}）是 {r["num"]} → {mark}')
    if skipped:
        L.append('- 计划中未执行：' + '、'.join(f'{t}→{x}' for t, x in skipped))
    if placed:
        L.append(f'- 新牌 {placed[0]} {tname(st, placed[0])} {"明插（翻开）" if placed[1] else "暗插"}，位置：{placed[2]}')
    elif wrong:
        L.append(f'- 自己翻开 {riw}：{tname(st, riw)}')
    L += ['', board_line(st)]
    if st['winner']:
        L += ['', f'## 🏆 {N[st["winner"]]} 获胜！']
    append_live(st, '\n'.join(L))

    for r in rec['results']:
        print(f'{"✅" if r["ok"] else "❌"} {r["target"]} 猜 {r["num"]}（实际 {r["actual"]}）')
    if skipped:
        print('未执行：' + '、'.join(f'{t}→{x}' for t, x in skipped))
    if placed:
        print(f'新牌 {placed[0]} {tname(st, placed[0])} {"明插" if placed[1] else "暗插"}')
    elif wrong:
        print(f'自翻 {riw} {tname(st, riw)}')
    print_status(st)


def print_status(st):
    N = st['names']
    b, w = pool_count(st)
    print(f'{N["A"]}（A）：{god_row(st, "A")}（暗 {len(hidden(st, "A"))}）')
    print(f'{N["B"]}（B）：{god_row(st, "B")}（暗 {len(hidden(st, "B"))}）')
    print(f'牌堆：黑{b} 白{w}')
    if st['winner']:
        print(f'🏆 {N[st["winner"]]} 获胜！对局结束')
    else:
        print(f'下一手：{N[st["turn"]]}（{st["turn"]}，第 {st["turn_no"]} 手）')


def cmd_status(a, key):
    st = load(a.dir, key)
    print(f'{st["title"]}　开场已记录：{", ".join(st["opened"]) or "无"}')
    print_status(st)


def cmd_comment(a, key):
    st = load(a.dir, key)
    append_live(st, f'> 🃏 **发牌员**：{a.text}')
    print('✅ 已写入直播稿')


def cmd_final_prompt(a, key):
    st = load(a.dir, key)
    p = a.player
    N = st['names']
    if not st['winner']:
        die('对局还没结束')
    L = [f'━━ {st["title"]} · 终局 ━━']
    new = new_events(st, p)
    if new:
        L.append('【上次以来发生的事】')
        L += ['- ' + x for x in new]
    L.append('【全部亮牌】')
    for q in (p, OPP[p]):
        who = '你' if q == p else N[q]
        L.append(f'{who}（左→右）：' + ' | '.join(f'{tid} {tname(st, tid)}' for tid in st['rows'][q]))
    L.append(f'结果：{N[st["winner"]]} 获胜。')
    L.append('请最后回复一次 JSON：{"table_talk": "终局感言（对手会看到，60 字以内）", '
             '"audience_note": "给观众的复盘（3–5 句、200 字以内）：这局的关键转折、你哪一手的取舍现在怎么看。'
             '同样只写结论和要点，不需要复述完整推理。"}')
    save(a.dir, st, key)
    print('\n'.join(L))


def cmd_final(a, key):
    st = load(a.dir, key)
    N = st['names']
    obj = read_json()
    talk, note = text_field(obj, 'table_talk'), text_field(obj, 'audience_note')
    if not st.get('final_header'):
        append_live(st, '## 终局感言')
        st['final_header'] = True
        save(a.dir, st, key)
    append_live(st, f'### {N[a.player]}\n\n💬 「{talk}」\n\n🎙️ {note}')
    print(f'✅ 已记录 {N[a.player]} 的终局感言')


def replay_check(st):
    """按种子重放：起手牌、先手、每一次摸牌（按选手当时想摸的颜色）都要对得上。"""
    pool, hands, first = make_deal(st['seed'], st.get('first_fixed'))
    if first != st['first']:
        return False, '先手对不上'
    for p in 'AB':
        exp = sorted((t['c'], t['n']) for t in hands[p])
        got = sorted((st['tiles'][f'{p}{i}']['c'], st['tiles'][f'{p}{i}']['n']) for i in range(1, 5))
        if exp != got:
            return False, f'{p} 的起手牌对不上'
    pool = list(pool)
    for d in st['draws']:
        idx = next((i for i, t in enumerate(pool) if t['c'] == d['wanted']), None)
        if idx is None:
            idx = 0
        t = pool.pop(idx)
        if (t['c'], t['n']) != (d['c'], d['n']):
            return False, f'摸牌顺序对不上：{d}'
    return True, f'起手牌、先手和 {len(st["draws"])} 次摸牌全部吻合'


def cmd_reveal(a, key):
    st = load(a.dir, key)
    if not st['winner'] and not a.force:
        die('对局还没结束（确实要提前公开请加 --force）')
    ok, msg = replay_check(st)
    ff = st.get('first_fixed')
    extra = f' --first {ff}' if ff else ''
    append_live(st, f'## 种子公开\n\n- 种子：`{st["seed"]}`\n- SHA-256：`{sha(st["seed"])}`'
                    f'（与开局公布的一致即说明没换过牌）\n'
                    f'- 复验：{"通过" if ok else "失败"}——{msg}\n'
                    f'- 自己复算：`python3 engine.py verify --seed {st["seed"]}{extra}`')
    print(f'种子：{st["seed"]}')
    print(f'SHA-256：{sha(st["seed"])}（开局公布：{st["seed_hash"]}）')
    print(('✅ 复验通过：' if ok else '❌ 复验失败：') + msg)


def cmd_history(a, key):
    st = load(a.dir, key)
    for e in st['events']:
        s = fmt_event(st, e, a.player)
        if s:
            print('- ' + s)


def cmd_verify(a):
    pool, hands, first = make_deal(a.seed, a.first)
    print(f'SHA-256：{sha(a.seed)}')
    print(f'先手：{first}' + ('（指定）' if a.first else '（种子随机）'))
    for p in 'AB':
        print(f'{p}：' + ' '.join(f'{CN[t["c"]]}{t["n"]}' for t in sorted(hands[p], key=sortkey)))
    print('牌堆顺序：' + ' '.join(f'{CN[t["c"]]}{t["n"]}' for t in pool))
    print('（摸牌规则：选手指定颜色时，从牌堆顺序里取第一张该颜色的牌；该色摸完就取第一张。）')


def main():
    ap = argparse.ArgumentParser(description='达芬奇密码 AI 对局发牌引擎')
    sub = ap.add_subparsers(dest='cmd', required=True)

    def add(name, needs_key=True, player=False):
        s = sub.add_parser(name)
        s.add_argument('--dir', default='davinci-match', help='对局目录（状态与直播稿）')
        if needs_key:
            s.add_argument('--key', required=True)
        if player:
            s.add_argument('--player', required=True, choices=['A', 'B'])
        return s

    s = add('init', needs_key=False)
    s.add_argument('--names', default='甲,乙')
    s.add_argument('--persona-a', default='')
    s.add_argument('--persona-b', default='')
    s.add_argument('--first', choices=['A', 'B'], help='指定先手；不给则由种子随机（掷硬币）')
    s.add_argument('--title', default='第一局')
    s.add_argument('--live', default='live.md')
    s.add_argument('--force', action='store_true')
    s = add('prompt', player=True)
    s.add_argument('--again', action='store_true')
    for name in ('open', 'start', 'play', 'history', 'final-prompt', 'final'):
        add(name, player=True)
    add('status')
    s = add('comment')
    s.add_argument('--text', required=True)
    s = add('reveal')
    s.add_argument('--force', action='store_true')
    s = sub.add_parser('verify')
    s.add_argument('--seed', required=True)
    s.add_argument('--first', choices=['A', 'B'])
    a = ap.parse_args()
    if a.cmd == 'init':
        return cmd_init(a)
    if a.cmd == 'verify':
        return cmd_verify(a)
    key = bytes.fromhex(a.key)
    {'prompt': cmd_prompt, 'open': cmd_open, 'start': cmd_start, 'play': cmd_play, 'status': cmd_status,
     'comment': cmd_comment, 'final-prompt': cmd_final_prompt, 'final': cmd_final, 'reveal': cmd_reveal,
     'history': cmd_history}[a.cmd](a, key)


if __name__ == '__main__':
    main()
