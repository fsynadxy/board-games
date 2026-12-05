#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""达芬奇密码 · AI 对局发牌引擎（两人局，24 张，无百搭）

发牌员用它发牌、生成各方视图、判定猜牌、记直播稿。
- 对局状态加密存在 <dir>/state.bin。密钥只在 init 时打印一次，之后每条命令用 --key 传入，不落盘。
- 直播稿（上帝视角，含双方底牌和选手写给观众的解说）在对局进行中也加密存放：
  选手子代理有读文件的能力，明文直播稿等于把底牌摆在桌上。对局结束 reveal 时才导出明文。
  进行中想看就用 live（打印给发牌员），确实要明文文件再用 export。
- 洗牌完全由随机种子决定：开局公布种子的 SHA-256，终局公布种子，reveal 会按种子重放核对。
- 规则按原版：牌分黑白两色，颜色是公开信息（立着的牌背能看出颜色），只有数字是暗的。
- 必错的猜测（同一张牌再猜已排除的数字，或猜的颜色和数字自己已经看得到）按原版是合法的：默认照常结算，
  只在发牌员输出和直播稿里标 ⚠️，方便解说，也不掩盖模型之间的差距。init 加 --guard 时改为退回让选手重交。

选手两种接法：常驻模式（同一个子代理打完整局，每手只发增量视图）；自包含模式（--full，每手发一份
带规则、全部公开记录和它自己之前发言的完整提示词，适合每手新开一个子代理或用命令行一次性调用，见 arena.py）。

输出约定：要转发给选手的内容夹在「═══ 以下原文转发给 …」和「═══ 转发结束 ═══」之间，
只转发这两行之间的文字；其余输出都只给发牌员看，可能含双方底牌。

命令（除 init / verify 外都要 --key）：
  init     --names 甲,乙 [--persona-a ..] [--persona-b ..] [--first A|B] [--title ..] [--live ..] [--dealer ..] [--guard] [--force]
  prompt   --player A [--again|--full]  选手的开局消息（--again：常驻选手的下一局；--full：自包含版）
  open     --player A  < 回复       记录开场 JSON
  start    --player A [--full]      回合开始：摸牌并打印该选手视图（--full：带规则和全部记录的自包含版；重复执行原样再打印）
  play     --player A  < 回复       结算这一手（必错的猜测默认照常结算并标 ⚠️；init 加 --guard 则退回重交）
  status                            上帝视角局面、轮到谁、是否结束
  comment  --text ..                发牌员插话，记进直播稿
  live     [--tail N]               打印直播稿（发牌员看，含底牌）
  export   [--out 路径]             把直播稿导出成明文文件（对局中导出有泄底风险）
  final-prompt --player A [--full]  终局消息（--full：自包含版）
  final    --player A  < 回复       记录终局感言
  reveal                            公开种子、按种子复验，并导出最终直播稿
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
DEALER_ONLY = '【发牌员专用 · 可能含双方底牌，不要转发给选手】'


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


def visible_to(st, p):
    """选手 p 看得到数字的牌：自己所有的牌（含刚摸到的），以及双方已翻开的牌。"""
    seen = set()
    for tid, t in st['tiles'].items():
        if tid[0] == p or t['rev']:
            seen.add((t['c'], t['n']))
    return seen


def certainly_wrong(st, p, tid, num):
    """必错的猜测：返回原因；否则返回 None。只用选手 p 自己掌握的信息判断。"""
    if num in st['wrong'].get(tid, []):
        return f'{tid} 之前已经被猜错过 {num}'
    c = st['tiles'][tid]['c']
    if (c, num) in visible_to(st, p):
        return f'{CN[c]}{num} 你已经看得到（在你手里或已经翻开），{tid} 不可能是 {num}'
    return None


# ───────────────────────── 直播稿（对局中加密） ─────────────────────────
def log(st, text):
    st.setdefault('live_chunks', []).append(text.rstrip('\n'))


def live_text(st):
    return '\n\n'.join(st.get('live_chunks', [])) + '\n'


def free_path(path):
    """目标文件已存在就自动加后缀，免得系列赛把上一局的直播稿盖掉。"""
    if not os.path.exists(path):
        return path
    base, ext = os.path.splitext(path)
    k = 2
    while os.path.exists(f'{base}-{k}{ext}'):
        k += 1
    return f'{base}-{k}{ext}'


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


def events_since(st, v):
    lines = [fmt_event(st, e, v) for e in st['events'][st['seen'][v]:]]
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


def opening_view(st, v):
    N = st['names']
    L = [f'━━ {st["title"]} · 开局 · 你是 {N[v]}（编号 {v}）━━',
         f'先手：{N[st["first"]]}' + ('（就是你）' if st['first'] == v else '')]
    L += board_view(st, v)
    L.append('请只回复开场 JSON。')
    return '\n'.join(L)


def turn_view(st, v):
    """生成回合视图并推进「已看到」的游标。只在 start 第一次执行时调用。
    返回 (常驻版, 核心版)：常驻版带「上次以来发生的事」；核心版不带，给自包含提示词拼装用。"""
    N = st['names']
    head = f'━━ {st["title"]} · 第 {st["turn_no"]} 手 · 轮到你（{N[v]}，编号 {v}）━━'
    new = events_since(st, v)
    st['seen'][v] = len(st['events'])
    inc = (['【上次以来发生的事】'] + ['- ' + x for x in new]) if new else []
    L = []
    L += board_view(st, v)
    pend = st['pending']
    tid = pend['tid']
    if tid:
        t = st['tiles'][tid]
        if pend.get('wanted') and pend['wanted'] != t['c']:
            L.append(f'（你想摸{CN[pend["wanted"]]}牌，但{CN[pend["wanted"]]}牌已经摸完了，改摸了一张{CN[t["c"]]}牌。）')
        i = slot(st, v, t)
        row = st['rows'][v][:i] + [tid] + st['rows'][v][i:]
        L.append(f'【你本回合摸到】{tid}：{CN[t["c"]]}{t["n"]}。它的位置将是 {where(row, i)}——'
                 f'你猜中后停手则暗插，猜错则明插。')
    else:
        L.append('【牌堆已空】本回合不摸牌。若猜错，你必须翻开一张自己的暗牌：请在 reveal_if_wrong 里指定。')
    L.append('请只回复本回合 JSON。')
    return '\n'.join([head] + inc + L), '\n'.join([head] + L)


def history_block(st, v):
    lines = [fmt_event(st, e, v) for e in st['events']]
    lines = [x for x in lines if x]
    return '【到目前为止的公开记录】\n' + ('\n'.join('- ' + x for x in lines) if lines else '（还没有任何事件）')


def own_notes(st, v):
    out = []
    for r in st['turns']:
        if r['p'] != v:
            continue
        when = '开场' if r['turn'] == 0 else f'第 {r["turn"]} 手'
        out.append(f'- {when}：💬「{r.get("talk", "")}」　🎙️ {r.get("note", "")}')
    return ('【你自己之前的场上发言和观众解说】\n' + '\n'.join(out)) if out else ''


MEMORY = {
    'keep': '这局会打很多回合：每轮到你，我就把最新局面发给你，之前的对话你都记得。',
    'full': ('这局会打很多回合。每轮到你，我都会把规则、到目前为止的全部公开记录、你自己之前的场上发言和观众解说'
             '一起发给你，所以你不需要记得之前的对话，以这条消息为准即可。'),
}


def render_prompt(st, p, memory, task, view):
    N = st['names']
    tpl = open(TEMPLATE, encoding='utf-8').read().split('<!-- TEMPLATE START -->', 1)[1]
    per = st['personas'][p]
    repl = {
        '<<NAME>>': N[p], '<<OPP>>': N[OPP[p]], '<<ME>>': p, '<<OPPID>>': OPP[p],
        '<<MEMORY>>': MEMORY[memory], '<<TASK>>': task,
        '<<PERSONA>>': (f'【你的人设】\n{per}。人设只影响你说话的语气，策略完全由你自己决定，请认真地想赢。\n'
                        if per else '【目标】\n请认真地想赢。\n'),
        '<<GUARD>>': ('必错的猜测会被我退回、请你重交：比如在同一张牌上再猜一个已经被排除的数字，'
                      '或者猜的颜色和数字你已经看得到（在你手里或已经翻开）。\n' if st.get('guard') else ''),
        '<<VIEW>>': view,
    }
    for k_, v_ in repl.items():
        tpl = tpl.replace(k_, v_)
    return re.sub(r'\n{3,}', '\n\n', tpl).strip()


def forward(st, p, text):
    N = st['names']
    print(f'═══ 以下原文转发给 {N[p]}（{p}）═══')
    print(text)
    print('═══ 转发结束 ═══')


# ───────────────────────── 读选手回复 ─────────────────────────
def read_reply(*want):
    """从选手回复里取 JSON。
    回复可能夹着说明文字、代码块，甚至先写一版草稿再写正式版：先试整段解析，
    不行就从每个「{」起逐个尝试解析，取最后一个含有所需字段的对象。"""
    raw = sys.stdin.read()
    s = raw.strip()
    s = re.sub(r'^```(?:json)?\s*|\s*```$', '', s)
    try:
        obj = json.loads(s)
        if isinstance(obj, dict) and (not want or any(k in obj for k in want)):
            return obj
    except json.JSONDecodeError:
        pass
    dec = json.JSONDecoder()
    found = []
    for m in re.finditer(r'\{', raw):
        try:
            obj, _ = dec.raw_decode(raw, m.start())
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            found.append(obj)
    good = [o for o in found if not want or any(k in o for k in want)]
    if not good:
        die('没在回复里找到可解析的 JSON' + (f'（需要含有 {"/".join(want)} 字段）' if want else '')
            + '：请让选手只回复一个 JSON 对象')
    return good[-1]


def text_field(obj, k):
    v = obj.get(k) or ''
    return str(v).strip()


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
    live = free_path(os.path.join(a.dir, a.live))
    st = {'seed': seed, 'seed_hash': sha(seed), 'first_fixed': a.first, 'pool': pool, 'tiles': {}, 'rows': {},
          'counter': {}, 'first': first, 'turn': first, 'turn_no': 1, 'pending': None,
          'pref': {'A': None, 'B': None}, 'wrong': {}, 'events': [], 'seen': {'A': 0, 'B': 0},
          'turns': [], 'winner': None, 'opened': [], 'finals': [], 'names': {'A': names[0], 'B': names[1]},
          'personas': {'A': a.persona_a or '', 'B': a.persona_b or ''}, 'title': a.title, 'live': live,
          'draws': [], 'final_views': {}, 'final_full': {}, 'live_chunks': [], 'guard': bool(a.guard),
          'dealer': a.dealer or '运行本 skill 的 AI 助手'}
    for p in 'AB':
        st['rows'][p] = []
        for i, t in enumerate(sorted(hands[p], key=sortkey), 1):
            tid = f'{p}{i}'
            st['tiles'][tid] = {'c': t['c'], 'n': t['n'], 'rev': False}
            st['rows'][p].append(tid)
        st['counter'][p] = 4
    N = st['names']
    b, w = pool_count(st)

    def who(p):
        per = st['personas'][p]
        return f"**{N[p]}**（编号 {p}{'，' + per if per else ''}）"

    log(st, f'# 达芬奇密码 · {a.title}：{N["A"]} vs {N["B"]}')
    log(st, f"- 发牌员：{st['dealer']}（胜负由规则引擎判定）\n"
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
    save(a.dir, st, bytes.fromhex(key_hex))
    print(DEALER_ONLY)
    print(f'KEY={key_hex}')
    print(f'种子哈希：{st["seed_hash"]}')
    print(f'先手：{N[first]}（{first}）')
    print(f'{N["A"]}（A）：{god_row(st, "A")}')
    print(f'{N["B"]}（B）：{god_row(st, "B")}')
    print(f'直播稿对局中加密保存，终局 reveal 时导出到：{live}')
    print('必错的猜测：' + ('退回重交（--guard）' if a.guard else '照原版规则结算，标 ⚠️'))


def cmd_prompt(a, key):
    st = load(a.dir, key)
    p = a.player
    N = st['names']
    v = opening_view(st, p)          # 不推进游标：重复执行不会让选手漏看事件
    if a.again:
        text = (f'{st["title"]}开始！规则和回复格式与之前完全相同。重新洗牌发牌，编号从头开始'
                f'（你仍是 {p}，你的牌是 {p}1、{p}2……；与之前同名编号无关）。之前对局的经验你可以随便用。\n\n'
                '请先回复开场 JSON：{"table_talk": "开场白", "audience_note": "你对开局局面的判断", '
                '"next_draw": "black 或 white"}\n\n' + v)
        forward(st, p, text)
        return
    forward(st, p, render_prompt(st, p, 'full' if a.full else 'keep', '下面是你的开局信息，请回复开场 JSON：', v))


def cmd_open(a, key):
    st = load(a.dir, key)
    p = a.player
    N = st['names']
    if p in st['opened']:
        die(f'{N[p]} 已经开过场了')
    obj = read_reply('next_draw', 'table_talk')
    nd = text_field(obj, 'next_draw').lower()
    if nd not in COLORS:
        die('next_draw 必须是 black 或 white')
    talk, note = text_field(obj, 'table_talk'), text_field(obj, 'audience_note')
    st['pref'][p] = nd
    st['opened'].append(p)
    if talk:
        st['events'].append({'type': 'talk', 'p': p, 'text': talk})
    st['turns'].append({'turn': 0, 'p': p, 'talk': talk, 'note': note, 'next_draw': nd})
    log(st, f'### 开场 · {N[p]}\n\n💬 「{talk}」\n\n🎙️ {note}\n\n（第一回合想摸：{CN[nd]}牌）')
    save(a.dir, st, key)
    print(f'✅ {N[p]} 开场已记录，第一回合摸 {CN[nd]}牌')


def cmd_start(a, key):
    st = load(a.dir, key)
    p = a.player
    N = st['names']
    if st['winner']:
        die(f'对局已结束，{N[st["winner"]]} 获胜')
    if st['turn'] != p:
        die(f'现在轮到 {N[st["turn"]]}（{st["turn"]}）')
    missing = [q for q in 'AB' if q not in st['opened']]
    if missing:
        die('还有选手没开场：' + '、'.join(N[q] for q in missing) + '。先把 prompt 发给它，再用 open 记录开场 JSON')
    pend = st['pending']
    if pend and pend['turn'] == st['turn_no'] and pend.get('view'):
        forward(st, p, full_turn(st, p) if a.full else pend['view'])   # 重复执行：原样再打印，不再摸牌
        return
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
    st['pending']['view'], st['pending']['core'] = turn_view(st, p)
    save(a.dir, st, key)
    forward(st, p, full_turn(st, p) if a.full else st['pending']['view'])


def full_turn(st, p):
    """自包含版：规则 + 全部公开记录 + 自己之前的发言 + 本回合局面。选手不需要记得任何前情。"""
    parts = [history_block(st, p), own_notes(st, p), st['pending']['core']]
    return render_prompt(st, p, 'full', '下面是到目前为止的记录和本回合的局面，请回复本回合 JSON：',
                         '\n\n'.join(x for x in parts if x))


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
    obj = read_reply('guesses')

    # ---- 校验：不通过就不改任何状态，把报错原样转给选手让它重交 ----
    gs = obj.get('guesses')
    if not isinstance(gs, list) or not gs:
        die('guesses 必须是非空列表，例如 [{"target": "B3", "number": 5}]')
    plan, seen, combos = [], set(), set()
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
        if st.get('guard'):
            why = certainly_wrong(st, p, tid, num)
            if why:
                die(f'这一猜必错：{why}。请换一个数字或换一张牌重交')
        combo = (st['tiles'][tid]['c'], num)
        if st.get('guard') and combo in combos:
            die(f'计划里有两张牌都猜成了{CN[combo[0]]}{num}，同一张牌不可能出现两次')
        seen.add(tid)
        combos.add(combo)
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
        blunder = certainly_wrong(st, p, tid, num)
        ok = t['n'] == num
        done += 1
        st['events'].append({'type': 'guess', 'p': p, 'target': tid, 'num': num, 'ok': ok})
        rec['results'].append({'target': tid, 'num': num, 'actual': t['n'], 'ok': ok, 'blunder': blunder})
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
        L.append(f'- 猜 {r["target"]}（{CN[st["tiles"][r["target"]]["c"]]}）是 {r["num"]} → {mark}'
                 + (f'　⚠️ 必错的一猜：{r["blunder"]}' if r.get('blunder') else ''))
    if skipped:
        L.append('- 计划中未执行：' + '、'.join(f'{t}→{x}' for t, x in skipped))
    if placed:
        L.append(f'- 新牌 {placed[0]} {tname(st, placed[0])} {"明插（翻开）" if placed[1] else "暗插"}，位置：{placed[2]}')
    elif wrong:
        L.append(f'- 自己翻开 {riw}：{tname(st, riw)}')
    L += ['', board_line(st)]
    if st['winner']:
        L += ['', f'## 🏆 {N[st["winner"]]} 获胜！']
    log(st, '\n'.join(L))
    save(a.dir, st, key)

    print(DEALER_ONLY)
    for r in rec['results']:
        print(f'{"✅" if r["ok"] else "❌"} {r["target"]} 猜 {r["num"]}（实际 {r["actual"]}）'
              + (f'　⚠️ 必错的一猜：{r["blunder"]}' if r.get('blunder') else ''))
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
    print(DEALER_ONLY)
    print(f'{st["title"]}　已开场：{", ".join(st["opened"]) or "无"}　已交终局感言：{", ".join(st["finals"]) or "无"}')
    print_status(st)


def cmd_comment(a, key):
    st = load(a.dir, key)
    log(st, f'> 🃏 **发牌员**：{a.text}')
    save(a.dir, st, key)
    print('✅ 已记进直播稿')


def cmd_live(a, key):
    st = load(a.dir, key)
    chunks = st.get('live_chunks', [])
    if a.tail:
        chunks = chunks[-a.tail:]
    print(DEALER_ONLY)
    print('\n\n'.join(chunks))


def cmd_export(a, key):
    st = load(a.dir, key)
    out = a.out or st['live']
    with open(out, 'w', encoding='utf-8') as f:
        f.write(live_text(st))
    if not st['winner']:
        print('⚠️ 对局还在进行：导出的明文含双方底牌，选手子代理如果读文件就能看到。看完建议删掉。')
    print(f'✅ 直播稿已导出：{out}')


def cmd_final_prompt(a, key):
    st = load(a.dir, key)
    p = a.player
    N = st['names']
    if not st['winner']:
        die('对局还没结束')
    store = st['final_full'] if a.full else st['final_views']
    if p in store:
        forward(st, p, store[p])   # 重复执行：原样再打印
        return
    L = [f'━━ {st["title"]} · 终局 ━━']
    if a.full:
        L.insert(0, f'你是「{N[p]}」（编号 {p}），刚刚和 AI 选手「{N[OPP[p]]}」打完一局有观众的「达芬奇密码」。'
                    '我是这局的发牌员。下面是整局的公开记录和全部亮牌。\n')
        L.append(history_block(st, p))
        notes = own_notes(st, p)
        if notes:
            L.append(notes)
    else:
        new = events_since(st, p)
        st['seen'][p] = len(st['events'])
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
    text = '\n'.join(L)
    store[p] = text
    save(a.dir, st, key)
    forward(st, p, text)


def cmd_final(a, key):
    st = load(a.dir, key)
    N = st['names']
    p = a.player
    if not st['winner']:
        die('对局还没结束，不能记终局感言')
    if p in st['finals']:
        die(f'{N[p]} 的终局感言已经记过了')
    obj = read_reply('table_talk', 'audience_note')
    talk, note = text_field(obj, 'table_talk'), text_field(obj, 'audience_note')
    if not st['finals']:
        log(st, '## 终局感言')
    st['finals'].append(p)
    log(st, f'### {N[p]}\n\n💬 「{talk}」\n\n🎙️ {note}')
    save(a.dir, st, key)
    print(f'✅ 已记录 {N[p]} 的终局感言')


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
    if not st.get('revealed'):
        log(st, f'## 种子公开\n\n- 种子：`{st["seed"]}`\n- SHA-256：`{sha(st["seed"])}`'
                f'（与开局公布的一致即说明没换过牌）\n'
                f'- 复验：{"通过" if ok else "失败"}——{msg}\n'
                f'- 自己复算：`python3 engine.py verify --seed {st["seed"]}{extra}`')
        st['revealed'] = True
    with open(st['live'], 'w', encoding='utf-8') as f:
        f.write(live_text(st))
    save(a.dir, st, key)
    print(f'种子：{st["seed"]}')
    print(f'SHA-256：{sha(st["seed"])}（开局公布：{st["seed_hash"]}）')
    print(('✅ 复验通过：' if ok else '❌ 复验失败：') + msg)
    print(f'✅ 直播稿已导出：{st["live"]}')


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
        s.add_argument('--dir', default='davinci-match', help='对局目录（加密状态；终局导出的直播稿也放这里）')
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
    s.add_argument('--live', default='live.md', help='终局导出的直播稿文件名；已存在会自动加 -2、-3 后缀')
    s.add_argument('--guard', action='store_true', help='退回必错的猜测（表演赛更好看；比较模型时别开）')
    s.add_argument('--dealer', default='', help='直播稿里发牌员的称呼，默认「运行本 skill 的 AI 助手」')
    s.add_argument('--force', action='store_true')
    s = add('prompt', player=True)
    s.add_argument('--again', action='store_true', help='常驻选手的下一局')
    s.add_argument('--full', action='store_true', help='自包含版（每手新开选手时用）')
    for name in ('start', 'final-prompt'):
        s = add(name, player=True)
        s.add_argument('--full', action='store_true', help='自包含版：带规则和全部公开记录')
    for name in ('open', 'play', 'history', 'final'):
        add(name, player=True)
    add('status')
    s = add('comment')
    s.add_argument('--text', required=True)
    s = add('live')
    s.add_argument('--tail', type=int, default=0)
    s = add('export')
    s.add_argument('--out')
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
     'comment': cmd_comment, 'live': cmd_live, 'export': cmd_export, 'final-prompt': cmd_final_prompt,
     'final': cmd_final, 'reveal': cmd_reveal, 'history': cmd_history}[a.cmd](a, key)


if __name__ == '__main__':
    main()
