# -*- coding: utf-8 -*-
"""把剧本 cue 编排成时间轴：每个可动的东西都是关于时间 t 的轨道，渲染时按 t 取值。"""
import math
import os
import wave
from bisect import bisect_right

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

W, H, FPS = 1280, 720, 30
NAMES = {'A': 'Clau', 'B': 'Claudette'}
OTHER = {'A': 'B', 'B': 'A'}

# 站位
POS = {'stage': {'A': 440, 'B': 840}, 'board': {'A': 178, 'B': 1103}}
SPRITE_H = {'A': 480, 'B': 480}           # 两人等大
FLOOR = 712

# 牌桌
PANEL = (340, 132, 940, 604)
TW, TH, GAP = 56, 80, 8
ROW_Y = {'A': 292, 'B': 470}
SLOT = {'A': (312, 400), 'B': (968, 400)}  # 摸到的牌先悬在手边（两行中间的高度）
POOL_PT = (640, 381)


# ───────────────────────── 缓动与轨道 ─────────────────────────
def _smooth(u):
    return u * u * (3 - 2 * u)


EASE = {
    'linear': lambda u: u,
    'inout': _smooth,
    'out': lambda u: 1 - (1 - u) ** 3,
    'in': lambda u: u ** 3,
    'back': lambda u: 1 + 2.2 * (u - 1) ** 3 + 1.2 * (u - 1) ** 2 if u < 1 else 1.0,
    'step': lambda u: 1.0,
}


class Track:
    """分段轨道。段按起点排序；取值时找最后一个起点 ≤ t 的段。"""

    def __init__(self, v):
        self.t0s = [-1e9]
        self.segs = [(-1e9, -1e9, v, v, 'step')]

    def at(self, t):
        i = bisect_right(self.t0s, t) - 1
        t0, t1, v0, v1, e = self.segs[i]
        if t >= t1 or t1 <= t0:
            return v1
        u = (t - t0) / (t1 - t0)
        return v0 + (v1 - v0) * EASE[e](u)

    def _add(self, seg):
        i = bisect_right(self.t0s, seg[0])
        self.t0s.insert(i, seg[0])
        self.segs.insert(i, seg)

    def set(self, t, v):
        self._add((t, t, v, v, 'step'))

    def to(self, t, dur, v, ease='inout'):
        self._add((t, t + dur, self.at(t), v, ease))


# ───────────────────────── 实体 ─────────────────────────
class Char:
    def __init__(self, who, x):
        self.who = who
        self.x = Track(x)
        self.expr = Track('neutral')
        self.speaking = []     # (t0, t1)
        self.hops = []         # t
        self.shakes = []       # t


class Tile:
    def __init__(self, tid, owner, c, n, game, view):
        self.id, self.owner, self.c, self.n, self.game, self.view = tid, owner, c, n, game, view
        self.x = Track(POOL_PT[0])
        self.y = Track(POOL_PT[1])
        self.alpha = Track(0.0)
        self.sx = Track(1.0)                       # 翻牌时横向压缩
        self.face = Track(1 if view == 'god' else 0)  # 隐藏视角下 0=牌背
        self.veil = Track(1.0)                     # 上帝视角下 1=暗牌（浅色数字）
        self.glow = Track(0.0)                     # 刚摸到的牌发光
        self.ring = Track(0.0)                     # 被指着猜
        self.ring_who = 'A'
        self.shakes = []
        self.excl = []                             # (t, 被猜错的数字)
        self.placed_t = math.inf
        self.revealed_t = math.inf


def sortkey(c, n):
    return (n, 0 if c == 'black' else 1)


def row_xs(n):
    total = n * TW + (n - 1) * GAP
    x0 = W / 2 - total / 2 + TW / 2
    return [x0 + i * (TW + GAP) for i in range(n)]


def wav_dur(path):
    with wave.open(path) as w:
        return w.getnframes() / w.getframerate()


# ───────────────────────── 时间轴 ─────────────────────────
class Timeline:
    def __init__(self):
        self.chars = {'A': Char('A', POS['stage']['A']), 'B': Char('B', POS['stage']['B'])}
        self.layout = Track('stage')
        self.board_alpha = Track(0.0)
        self.dark = Track(0.0)
        self.header = Track('')
        self.legend = Track('')
        self.active = Track('')
        self.pool = Track((0, 0))
        self.series = Track('')
        self.overlays = []     # dict(type, t0, t1, ...)
        self.audio = []        # (t, kind, payload, gain, pan)
        self.tiles = []
        self.score = {'A': 0, 'B': 0}
        self.g = None          # 当前这一局的状态
        self.mood = []         # (t, 'light'|'tense')
        self.voice_spans = []  # (t0, t1) 有人在说话，给 BGM 闪避用
        self.chapters = []     # (t, 标题) 给分镜表用
        self.log = []          # (t, 描述) 给分镜表用
        self.end = 0

    def ov(self, type_, t0, t1, **kw):
        d = dict(type=type_, t0=t0, t1=t1, **kw)
        self.overlays.append(d)
        return d

    def sfx(self, t, name, gain=1.0, pan=0.0):
        self.audio.append((t, 'sfx', name, gain, pan))


def build(script, voice_path):
    """voice_path(cue) -> wav 路径。"""
    T = Timeline()
    t = 0.3
    handlers = {
        'title': _title, 'stage': _stage, 'say': _line, 'think': _line, 'cap': _cap,
        'emote': _emote, 'expr': _expr, 'wait': _wait, 'game': _game, 'turn': _turn,
        'draw': _draw, 'guess': _guess, 'place': _place, 'win': _win, 'reveal_all': _reveal_all,
        'rps': _rps, 'coin': _coin,
    }
    T.voice_path = voice_path
    T.mood.append((0, 'light'))
    for c in script:
        t = handlers[c['k']](T, c, t)
    T.end = t + 0.4
    _trim_bubbles(T)
    T.overlays.sort(key=lambda o: o['t0'])
    return T


def _trim_bubbles(T):
    """同一个角色的下一句一开始，上一句的气泡就收起来。"""
    for who in 'AB':
        bs = sorted([o for o in T.overlays if o['type'] == 'bubble' and o['who'] == who], key=lambda o: o['t0'])
        for a, b in zip(bs, bs[1:]):
            a['t1'] = min(a['t1'], b['t0'] - 0.02)


# ───────────────────────── cue 处理 ─────────────────────────
def _title(T, c, t):
    dur = c['dur']
    T.ov('title', t, t + dur, text=c['text'], sub=c['sub'], style=c['style'])
    T.sfx(t, 'whoosh', 0.8)
    T.chapters.append((t, f"{c['text']}{' · ' + c['sub'].splitlines()[0] if c['sub'] else ''}"))
    if c['style'] == 'dark':
        T.mood.append((t, 'tense'))
    if c['style'] == 'end':
        T.mood.append((t, 'end'))
    return t + dur


def _stage(T, c, t):
    mode = c['mode']
    T.layout.set(t, mode)
    for who, ch in T.chars.items():
        ch.x.to(t, 0.9, POS[mode][who])
    if mode == 'stage':
        T.board_alpha.to(t, 0.6, 0.0)
        for tile in T.tiles:
            tile.alpha.to(t, 0.5, 0.0)
        T.dark.to(t, 1.0, 0.0)
        if T.mood[-1][1] == 'tense':
            T.mood.append((t, 'light'))
    else:
        T.board_alpha.to(t + 0.2, 0.6, 1.0)
    T.log.append((t, f'站位切换：{"两人居中对话" if mode == "stage" else "两边站立，中间牌桌"}'))
    return t + 0.9


def _line(T, c, t):
    who, kind = c['who'], c['k']
    path = T.voice_path(c)
    d = wav_dur(path)
    ch = T.chars[who]
    if c.get('e'):
        ch.expr.set(t, c['e'])
    if c.get('emote'):
        T.ov('emote', t + 0.05, t + 1.5, who=who, kind=c['emote'])
    if c.get('hop'):
        ch.hops.append(t + 0.05)
    lead = 0.12
    T.ov('bubble', t, t + max(d, 1.0) + 0.9, who=who, kind=kind, text=c['text'],
         maxw=330 if T.layout.at(t) == 'board' else 420)
    # 'think' = 心声：同一个声音，加混响、稍微压低
    T.audio.append((t + lead, 'voice' if kind == 'say' else 'think', path,
                    1.0 if kind == 'say' else 0.85, -0.25 if who == 'A' else 0.25))
    if kind == 'say':
        ch.speaking.append((t + lead, t + lead + d))
    T.voice_spans.append((t + lead, t + lead + d))
    T.log.append((t, ('【说】' if kind == 'say' else '【心声】') + f'{NAMES[who]}'
                  + (f'（{c["e"]}）' if c.get('e') else '') + f'：{c["text"]}'))
    gap = 0.3 if kind == 'say' else 0.38
    return t + lead + max(d, 0.55) + gap


def _cap(T, c, t):
    for o in T.overlays:
        if o['type'] == 'caption' and o['t1'] > t:
            o['t1'] = t
    T.ov('caption', t, t + c['dur'], text=c['text'])
    T.log.append((t, f'【发牌员字幕】{c["text"]}'))
    return t


def _emote(T, c, t):
    T.ov('emote', t, t + c['dur'], who=c['who'], kind=c['kind'])
    return t + min(c['dur'], 1.1)


def _expr(T, c, t):
    T.chars[c['who']].expr.set(t, c['e'])
    return t


def _wait(T, c, t):
    return t + c['dur']


def _game(T, c, t):
    for tile in T.tiles:
        tile.alpha.to(t, 0.4, 0.0)
    view = c['view']
    T.g = dict(n=c['n'], view=view, label=c['label'], rows={'A': [], 'B': []}, counter={'A': 0, 'B': 0},
               pending=None, wrong=False, tiles={}, pool=list(c['pool']))
    T.dark.to(t, 1.2, 1.0 if view == 'hidden' else 0.0)
    T.header.set(t, c['label'])
    T.legend.set(t, '上帝视角：浅色数字 = 暗牌　金边 = 已翻开' if view == 'god'
                 else '隐藏视角：只看得到翻开的牌')
    T.pool.set(t, tuple(T.g['pool']))
    T.series.set(t, f"总比分　Clau {T.score['A']} : {T.score['B']} Claudette")
    order = []
    for who in 'AB':
        for c_, n in sorted(c['hands'][who], key=lambda x: sortkey(*x)):
            T.g['counter'][who] += 1
            tid = f"{who}{T.g['counter'][who]}"
            tile = Tile(tid, who, c_, n, c['n'], view)
            T.tiles.append(tile)
            T.g['tiles'][tid] = tile
            T.g['rows'][who].append(tid)
            order.append(tile)
    # 交替发牌
    deal = [x for pair in zip(order[:4], order[4:]) for x in pair]
    t0 = t + 0.5
    for i, tile in enumerate(deal):
        ts = t0 + i * 0.12
        xs = row_xs(len(T.g['rows'][tile.owner]))
        idx = T.g['rows'][tile.owner].index(tile.id)
        tile.alpha.to(ts, 0.15, 1.0)
        tile.x.to(ts, 0.45, xs[idx], 'out')
        tile.y.to(ts, 0.45, ROW_Y[tile.owner], 'out')
        tile.placed_t = ts + 0.45
        T.sfx(ts, 'deal', 0.6)
    T.log.append((t, f'发牌：{c["label"]}；Clau {_hand_str(c["hands"]["A"])}；Claudette {_hand_str(c["hands"]["B"])}'))
    return t0 + len(deal) * 0.12 + 0.6


def _hand_str(h):
    return ' '.join(('黑' if c == 'black' else '白') + str(n) for c, n in sorted(h, key=lambda x: sortkey(*x)))


def _turn(T, c, t):
    who, no = c['who'], c['no']
    T.header.set(t, f"{T.g['label']}　" + ('开局' if no == 0 else f'第 {no} 手 · 轮到 {NAMES[who]}'))
    T.active.set(t, who if no else '')
    T.g['wrong'] = False
    # 轮到对方时，把自己上一手残留的强烈表情收回来，避免一直挂着
    other = T.chars[OTHER[who]]
    if other.expr.at(t) in ('surprise', 'flustered', 'troubled', 'happy', 'pout'):
        other.expr.set(t, 'neutral')
    return t + (0.25 if no else 0)


def _draw(T, c, t):
    who = c['who']
    g = T.g
    g['counter'][who] += 1
    tid = f"{who}{g['counter'][who]}"
    tile = Tile(tid, who, c['c'], c['n'], g['n'], g['view'])
    T.tiles.append(tile)
    g['tiles'][tid] = tile
    g['pending'] = tid
    g['wrong'] = False
    if c['c'] == 'black':
        g['pool'][0] -= 1
    else:
        g['pool'][1] -= 1
    T.pool.set(t + 0.1, tuple(g['pool']))
    sx, sy = SLOT[who]
    tile.alpha.to(t, 0.15, 1.0)
    tile.x.to(t, 0.6, sx, 'out')
    tile.y.to(t, 0.6, sy, 'out')
    tile.glow.to(t + 0.35, 0.3, 1.0)
    T.sfx(t, 'draw', 0.8)
    T.log.append((t, f'摸牌：{NAMES[who]} 摸到 {"黑" if c["c"] == "black" else "白"}{c["n"]}'
                  + ('（观众只看到颜色）' if g['view'] == 'hidden' else '')))
    return t + 0.95


def _flip(T, tile, t):
    tile.sx.to(t, 0.14, 0.0, 'in')
    tile.sx.to(t + 0.14, 0.18, 1.0, 'out')
    tile.face.set(t + 0.14, 1)
    tile.veil.set(t + 0.14, 0.0)
    tile.revealed_t = t + 0.14
    T.sfx(t, 'flip', 0.8)


def _guess(T, c, t):
    who, ok = c['who'], c['ok']
    tile = T.g['tiles'][c['target']]
    tile.ring_who = who
    tile.ring.to(t, 0.2, 1.0)
    suspense = 1.6 if c['slow'] else 0.6
    tr = t + 0.45 + suspense
    T.ov('badge', t, tr + 0.95, tile=tile, who=who, num=c['num'], ok=ok, tr=tr)
    T.sfx(t, 'pop', 0.8)
    if c['slow']:
        T.ov('suspense', t + 0.3, tr, who=who)
        T.sfx(t + 0.3, ('drumroll', suspense - 0.3), 0.7)
    if ok:
        _flip(T, tile, tr)
        T.sfx(tr + 0.1, 'correct', 0.9)
        T.ov('sparkle', tr + 0.14, tr + 0.9, tile=tile)
        T.chars[tile.owner].shakes.append(tr + 0.1)
        T.chars[who].hops.append(tr + 0.12)
    else:
        tile.shakes.append(tr)
        tile.excl.append((tr + 0.35, c['num']))
        T.g['wrong'] = True
        T.sfx(tr, 'wrong', 0.8)
        T.chars[who].shakes.append(tr + 0.05)
    tile.ring.to(tr + 0.55, 0.25, 0.0)
    T.log.append((t, f'猜牌：{NAMES[who]} 猜 {c["target"]} 是 {c["num"]} → {"猜中" if ok else "猜错"}'
                  + ('（慢镜头）' if c['slow'] else '')))
    return tr + (0.7 if ok else 0.95)


def _place(T, c, t):
    who = c['who']
    g = T.g
    tid = g['pending']
    tile = g['tiles'][tid]
    row = g['rows'][who]
    k = sortkey(tile.c, tile.n)
    i = 0
    while i < len(row) and sortkey(g['tiles'][row[i]].c, g['tiles'][row[i]].n) < k:
        i += 1
    row.insert(i, tid)
    xs = row_xs(len(row))
    for j, rid in enumerate(row):
        rt = g['tiles'][rid]
        if rid != tid:
            rt.x.to(t, 0.45, xs[j])
    tile.x.to(t + 0.1, 0.55, xs[i])
    tile.y.to(t + 0.1, 0.55, ROW_Y[who])
    tile.glow.to(t, 0.3, 0.0)
    tile.placed_t = t + 0.65
    if g['wrong']:
        _flip(T, tile, t + 0.25)
    T.sfx(t + 0.6, 'place', 0.9)
    g['pending'] = None
    T.log.append((t, f'插牌：{NAMES[who]} 的 {tid} ' + ('明插（翻开）' if g['wrong'] else '暗插')))
    return t + 0.85


def _win(T, c, t):
    who = c['who']
    T.score[who] += 1
    T.ov('banner', t, t + 2.9, who=who, text=c['text'])
    T.ov('confetti', t, t + 3.2, who=who, seed=int(t * 100))
    T.series.set(t + 0.4, f"总比分　Clau {T.score['A']} : {T.score['B']} Claudette")
    T.chars[who].hops.append(t + 0.1)
    T.chars[who].hops.append(t + 0.55)
    T.sfx(t, 'win', 0.9)
    T.active.set(t, '')
    T.log.append((t, f'胜负：{c["text"]}（总比分 {T.score["A"]}:{T.score["B"]}）'))
    return t + 3.0


def _reveal_all(T, c, t):
    i = 0
    for who in 'AB':
        for rid in T.g['rows'][who]:
            tile = T.g['tiles'][rid]
            if tile.revealed_t > t:
                _flip(T, tile, t + i * 0.38)
                i += 1
    T.log.append((t, '亮牌：翻开所有剩下的暗牌'))
    return t + i * 0.38 + 0.7


RPS_ZH = {'rock': '石头', 'paper': '布', 'scissors': '剪刀'}


def _rps(T, c, t):
    pa = T.voice_path(dict(k='say', who='A', text='石头、剪刀、布！', tts=None))
    pb = T.voice_path(dict(k='say', who='B', text='石头、剪刀、布！', tts=None))
    d = max(wav_dur(pa), wav_dur(pb))
    T.audio.append((t + 0.1, 'voice', pa, 0.75, -0.25))
    T.audio.append((t + 0.1, 'voice', pb, 0.75, 0.25))
    T.voice_spans.append((t + 0.1, t + 0.1 + d))
    words = [(t + 0.1 + d * k / 3, w) for k, w in enumerate(['石头！', '剪刀！', '布！'])]
    reveal = t + 0.1 + d + 0.05
    for tw, _ in words:
        T.sfx(tw, 'pop', 0.7)
    T.sfx(reveal, 'reveal', 0.9)
    T.sfx(reveal + 0.65, 'stamp', 0.9)
    T.ov('rps', t, reveal + 1.9, a=c['a'], b=c['b'], words=words, reveal=reveal)
    for ch in T.chars.values():
        ch.speaking.append((t + 0.1, t + 0.1 + d))
    T.log.append((t, f'猜拳：Clau 出{RPS_ZH[c["a"]]}，Claudette 出{RPS_ZH[c["b"]]} → 平局'))
    return reveal + 2.0


def _coin(T, c, t):
    T.ov('coin', t, t + 4.4, result=c['result'])
    T.sfx(t + 0.25, 'flick', 0.9)
    T.sfx(t + 0.3, ('spin', 2.1), 0.5)
    T.sfx(t + 2.45, 'clink', 0.9)
    T.sfx(t + 2.95, 'tada', 0.8)
    T.chars['B'].hops.append(t + 0.2)
    T.log.append((t, '抛硬币：Claudette 抛，正面 → Clau 先手'))
    return t + 4.4
