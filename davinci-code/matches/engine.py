#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""达芬奇密码 · 两人表演赛发牌引擎（24 张，无百搭）

- 对局状态加密存放在 state.bin，密钥只通过 --key 传入，不写入任何文件。
- 洗牌完全由种子决定：开局只公布种子的 SHA-256，终局公布种子，
  任何人都可以用 `python3 engine.py verify --seed <种子>` 复算开局。
- live.md 是观众直播稿（上帝视角）。

子命令（除 verify 外都要 --key）：
  init                      新开一局，打印密钥
  brief  --player A|B       开局视图（给选手）
  open   --player A|B       读入选手开场 JSON（stdin）
  start  --player A|B       回合开始：摸牌并打印该选手视图
  play   --player A|B       读入选手回合 JSON（stdin）并结算
  comment --text "..."      发牌员插话，写入直播稿
  god                       上帝视角局面
  history --player A|B      该选手视角的完整公开记录
  reveal                    终局公布种子
  verify --seed S           复算开局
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
STATE = os.environ.get('DVC_STATE') or os.path.join(HERE, 'state.bin')
LIVE = os.environ.get('DVC_LIVE') or os.path.join(HERE, 'live.md')

NAMES = {'A': 'Clau', 'B': 'Claudette'}
PERSONA = {'A': '温柔坦诚，好奇有分寸', 'B': '直率淡定，有点执拗'}
OPP = {'A': 'B', 'B': 'A'}
CN = {'black': '黑', 'white': '白'}
COLORS = ('black', 'white')


def die(msg, code=2):
    print('❌ ' + msg)
    sys.exit(code)


# ---------- 加密存储 ----------
def _stream(key, nonce, n):
    out = bytearray()
    ctr = 0
    while len(out) < n:
        out += hashlib.sha256(key + nonce + ctr.to_bytes(8, 'big')).digest()
        ctr += 1
    return bytes(out[:n])


def save(st, key):
    data = json.dumps(st, ensure_ascii=False).encode('utf-8')
    nonce = os.urandom(16)
    ct = bytes(x ^ y for x, y in zip(data, _stream(key, nonce, len(data))))
    tag = hmac.new(key, nonce + ct, 'sha256').digest()
    tmp = STATE + '.tmp'
    with open(tmp, 'wb') as f:
        f.write(nonce + tag + ct)
    os.replace(tmp, STATE)


def load(key):
    if not os.path.exists(STATE):
        die('还没有对局，先 init')
    with open(STATE, 'rb') as f:
        raw = f.read()
    nonce, tag, ct = raw[:16], raw[16:48], raw[48:]
    if not hmac.compare_digest(tag, hmac.new(key, nonce + ct, 'sha256').digest()):
        die('密钥不对，或状态文件被改动过')
    data = bytes(x ^ y for x, y in zip(ct, _stream(key, nonce, len(ct))))
    return json.loads(data.decode('utf-8'))


# ---------- 牌与局面 ----------
def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def sortkey(t):
    return (t['n'], 0 if t['c'] == 'black' else 1)


def make_deal(seed, first=None):
    """first 不给时由种子随机决定；给了就按约定（例如上局输家先手）。"""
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
    return (f"**局面**　Clau（暗 {len(hidden(st, 'A'))}）`{god_row(st, 'A')}`　｜　"
            f"Claudette（暗 {len(hidden(st, 'B'))}）`{god_row(st, 'B')}`　｜　牌堆 黑{b} 白{w}")


# ---------- 事件（公开记录） ----------
def fmt_event(e, v):
    p = e['p']
    who = '你' if p == v else NAMES[p] + ' '
    k = e['type']
    if k == 'talk':
        return None if p == v else f'{NAMES[p]} 说：「{e["text"]}」'
    if k == 'draw':
        return f'{who}摸了一张{CN[e["c"]]}牌'
    if k == 'nodraw':
        return f'牌堆已空，{who}本回合不摸牌'
    if k == 'guess':
        tgt = e['target']
        owner = '你的 ' if tgt[0] == v else f' {NAMES[tgt[0]]} 的 '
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
        return f'🏆 {NAMES[p]} 获胜！'
    return None


def view(st, v, opening=False):
    o = OPP[v]
    L = []
    if opening:
        L.append(f'━━ 开局 · 你是 {NAMES[v]}（编号 {v}）━━')
        L.append(f'先手：{NAMES[st["first"]]}' + ('（就是你）' if st['first'] == v else ''))
    else:
        L.append(f'━━ 第 {st["turn_no"]} 手 · 轮到你（{NAMES[v]}，编号 {v}）━━')
    new = [fmt_event(e, v) for e in st['events'][st['seen'][v]:]]
    new = [x for x in new if x]
    if new:
        L.append('【上次以来发生的事】')
        L += ['- ' + x for x in new]
    st['seen'][v] = len(st['events'])
    b, w = pool_count(st)
    L.append('【当前局面】')
    L.append(f'牌堆剩余：黑 {b} 张，白 {w} 张')
    L.append(f'你的牌（左→右，暗牌 {len(hidden(st, v))} 张）：' + own_row(st, v))
    L.append(f'{NAMES[o]} 的牌（左→右，暗牌 {len(hidden(st, o))} 张）：' + opp_row(st, o))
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


# ---------- 输入 ----------
def read_json():
    raw = sys.stdin.read()
    m = re.search(r'\{.*\}', raw, re.S)
    if not m:
        die('没找到 JSON')
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError as ex:
        die(f'JSON 解析失败：{ex}')


def text_field(obj, k):
    v = obj.get(k) or ''
    return str(v).strip()


def append_live(text):
    with open(LIVE, 'a', encoding='utf-8') as f:
        f.write(text.rstrip('\n') + '\n\n')


# ---------- 子命令 ----------
def cmd_init(a):
    if os.path.exists(STATE) and not a.force:
        die('已经有一局在进行了；确定要重开请加 --force')
    key_hex = secrets.token_hex(16)
    seed = secrets.token_hex(16)
    pool, hands, first = make_deal(seed, a.first)
    st = {'seed': seed, 'seed_hash': sha(seed), 'pool': pool, 'tiles': {}, 'rows': {}, 'counter': {},
          'first': first, 'turn': first, 'turn_no': 1, 'pending': None,
          'pref': {'A': None, 'B': None}, 'wrong': {}, 'events': [], 'seen': {'A': 0, 'B': 0},
          'turns': [], 'winner': None, 'opened': [], 'first_fixed': a.first}
    for p in 'AB':
        st['rows'][p] = []
        for i, t in enumerate(sorted(hands[p], key=sortkey), 1):
            tid = f'{p}{i}'
            st['tiles'][tid] = {'c': t['c'], 'n': t['n'], 'rev': False}
            st['rows'][p].append(tid)
        st['counter'][p] = 4
    save(st, bytes.fromhex(key_hex))
    b, w = pool_count(st)
    with open(LIVE, 'w', encoding='utf-8') as f:
        f.write(f'# 达芬奇密码 · 表演赛{a.title}：Clau vs Claudette\n\n')
    first_note = '（按约定指定）' if a.first else '（由种子随机决定）'
    append_live(
        f"- 发牌员：Claude（胜负由规则脚本 `engine.py` 判定）\n"
        f"- 选手：**Clau**（编号 A，{PERSONA['A']}） vs **Claudette**（编号 B，{PERSONA['B']}）\n"
        f"- 洗牌种子的 SHA-256（终局公布种子，可复验）：`{st['seed_hash']}`\n"
        f"- 先手：**{NAMES[first]}**{first_note}\n"
        f"- 记号：`A1:黑2` 是暗牌，`A1:〔黑2〕` 是已翻开的牌；💬 是场上发言（对手能看到），"
        f"🎙️ 是选手写给观众的解说（对手看不到），🃏 是发牌员插话。\n\n"
        f"## 起手牌（上帝视角）\n\n"
        f"- Clau：`{god_row(st, 'A')}`\n"
        f"- Claudette：`{god_row(st, 'B')}`\n"
        f"- 牌堆：黑 {b} 张，白 {w} 张\n\n"
        f"## 开场")
    print(f'KEY={key_hex}')
    print(f'种子哈希：{st["seed_hash"]}')
    print(f'先手：{NAMES[first]}')
    print(f'Clau：{god_row(st, "A")}')
    print(f'Claudette：{god_row(st, "B")}')


def cmd_brief(a, key):
    st = load(key)
    print(view(st, a.player, opening=True))
    save(st, key)


def cmd_open(a, key):
    st = load(key)
    p = a.player
    if p in st['opened']:
        die(f'{NAMES[p]} 已经开过场了')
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
    save(st, key)
    append_live(f'### 开场 · {NAMES[p]}\n\n💬 「{talk}」\n\n🎙️ {note}\n\n（第一回合想摸：{CN[nd]}牌）')
    print(f'✅ {NAMES[p]} 开场已记录，第一回合摸 {CN[nd]}牌')


def cmd_start(a, key):
    st = load(key)
    p = a.player
    if st['winner']:
        die(f'对局已结束，{NAMES[st["winner"]]} 获胜')
    if st['turn'] != p:
        die(f'现在轮到 {NAMES[st["turn"]]}')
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
    print(view(st, p))
    save(st, key)


def cmd_play(a, key):
    st = load(key)
    p, o = a.player, OPP[a.player]
    if st['winner']:
        die('对局已结束')
    if st['turn'] != p:
        die(f'现在轮到 {NAMES[st["turn"]]}')
    pend = st['pending']
    if not pend or pend['turn'] != st['turn_no']:
        die('这一手还没 start（没摸牌）')
    obj = read_json()

    # ---- 校验（不通过就不改任何状态）----
    gs = obj.get('guesses')
    if not isinstance(gs, list) or not gs:
        die('guesses 必须是非空列表')
    plan, seen = [], set()
    for g in gs:
        if not isinstance(g, dict):
            die('guesses 里每项都要是 {"target": ..., "number": ...}')
        tid = str(g.get('target', '')).strip().upper()
        if tid not in st['rows'][o]:
            die(f'{tid} 不是对手的牌')
        if st['tiles'][tid]['rev']:
            die(f'{tid} 已经是明牌了')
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
    if not nd and st['pool']:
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
    save(st, key)

    # ---- 直播稿 ----
    L = [f'### 第 {n} 手 · {NAMES[p]}', '']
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
        L.append(f'- 新牌 {placed[0]} {tname(st, placed[0])} {"明插（翻开）" if placed[1] else "暗插"}，'
                 f'位置：{placed[2]}')
    elif wrong:
        L.append(f'- 自己翻开 {riw}：{tname(st, riw)}')
    L += ['', board_line(st)]
    if st['winner']:
        L += ['', f'## 🏆 {NAMES[st["winner"]]} 获胜！']
    append_live('\n'.join(L))

    # ---- 给发牌员看的结算 ----
    for r in rec['results']:
        print(f'{"✅" if r["ok"] else "❌"} {r["target"]} 猜 {r["num"]}（实际 {r["actual"]}）')
    if skipped:
        print('未执行：' + '、'.join(f'{t}→{x}' for t, x in skipped))
    if placed:
        print(f'新牌 {placed[0]} {tname(st, placed[0])} {"明插" if placed[1] else "暗插"}')
    elif wrong:
        print(f'自翻 {riw} {tname(st, riw)}')
    print(f'Clau：{god_row(st, "A")}（暗 {len(hidden(st, "A"))}）')
    print(f'Claudette：{god_row(st, "B")}（暗 {len(hidden(st, "B"))}）')
    b, w = pool_count(st)
    print(f'牌堆：黑{b} 白{w}')
    print(f'🏆 {NAMES[st["winner"]]} 获胜！' if st['winner'] else f'下一手：{NAMES[st["turn"]]}（第 {st["turn_no"]} 手）')


def cmd_comment(a, key):
    load(key)  # 确认密钥正确
    append_live(f'> 🃏 **发牌员**：{a.text}')
    print('✅ 已写入直播稿')


def cmd_god(a, key):
    st = load(key)
    b, w = pool_count(st)
    print(f'第 {st["turn_no"]} 手，轮到 {NAMES[st["turn"]]}；胜者：{NAMES.get(st["winner"], "无")}')
    print(f'Clau：{god_row(st, "A")}（暗 {len(hidden(st, "A"))}）')
    print(f'Claudette：{god_row(st, "B")}（暗 {len(hidden(st, "B"))}）')
    print(f'牌堆：黑{b} 白{w}；摸牌偏好：{st["pref"]}')


def cmd_history(a, key):
    st = load(key)
    for e in st['events']:
        s = fmt_event(e, a.player)
        if s:
            print('- ' + s)


def cmd_reveal(a, key):
    st = load(key)
    if not st['winner'] and not a.force:
        die('对局还没结束')
    ff = st.get('first_fixed')
    extra = f' --first {ff}' if ff else ''
    append_live(f'## 种子公开\n\n- 种子：`{st["seed"]}`\n- SHA-256：`{sha(st["seed"])}`'
                f'（与开局公布的一致即说明没换过牌）\n- 复验：`python3 engine.py verify --seed {st["seed"]}{extra}`')
    print(f'种子：{st["seed"]}')


def cmd_verify(a):
    pool, hands, first = make_deal(a.seed, a.first)
    print(f'SHA-256：{sha(a.seed)}')
    print(f'先手：{NAMES[first]}' + ('（指定）' if a.first else '（种子随机）'))
    for p in 'AB':
        print(f'{NAMES[p]}：' + ' '.join(f'{CN[t["c"]]}{t["n"]}' for t in sorted(hands[p], key=sortkey)))
    print('牌堆顺序：' + ' '.join(f'{CN[t["c"]]}{t["n"]}' for t in pool))


def main():
    ap = argparse.ArgumentParser(description='达芬奇密码发牌引擎')
    sub = ap.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('init')
    s.add_argument('--force', action='store_true')
    s.add_argument('--first', choices=['A', 'B'], help='指定先手；不给则由种子随机')
    s.add_argument('--title', default='', help='标题后缀，例如「第二局」')
    for name in ('brief', 'open', 'start', 'play', 'history'):
        s = sub.add_parser(name)
        s.add_argument('--key', required=True)
        s.add_argument('--player', required=True, choices=['A', 'B'])
    s = sub.add_parser('comment')
    s.add_argument('--key', required=True)
    s.add_argument('--text', required=True)
    s = sub.add_parser('god')
    s.add_argument('--key', required=True)
    s = sub.add_parser('reveal')
    s.add_argument('--key', required=True)
    s.add_argument('--force', action='store_true')
    s = sub.add_parser('verify')
    s.add_argument('--seed', required=True)
    s.add_argument('--first', choices=['A', 'B'], help='若开局指定了先手，复验时也要给')
    a = ap.parse_args()
    if a.cmd == 'init':
        return cmd_init(a)
    if a.cmd == 'verify':
        return cmd_verify(a)
    key = bytes.fromhex(a.key)
    {'brief': cmd_brief, 'open': cmd_open, 'start': cmd_start, 'play': cmd_play, 'comment': cmd_comment,
     'god': cmd_god, 'history': cmd_history, 'reveal': cmd_reveal}[a.cmd](a, key)


if __name__ == '__main__':
    main()
