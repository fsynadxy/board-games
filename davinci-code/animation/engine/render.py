# -*- coding: utf-8 -*-
"""逐帧渲染：画面上的一切都是时间 t 的函数，所以可以多进程分段并行渲染。"""
import math
import os
import random

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from .timeline import (FLOOR, H, NAMES, PANEL, POOL_PT, ROW_Y, SPRITE_H, TH, TW, W, OTHER)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT = os.path.join(ROOT, 'assets', 'fonts', 'LXGWWenKai-Medium.ttf')
EMOJI = '/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf'
SS = 3  # 超采样倍数，抗锯齿

COL = {'A': (240, 132, 52), 'B': (222, 78, 62)}
INK = (88, 60, 46)
GOLD = (236, 172, 56)

_font_cache = {}


def font(size):
    if size not in _font_cache:
        _font_cache[size] = ImageFont.truetype(FONT, size)
    return _font_cache[size]


def ease(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3 - 2 * u)


def clamp01(u):
    return max(0.0, min(1.0, u))


# ───────────────────────── 基础绘图工具 ─────────────────────────
def fade(im, a):
    if a >= 0.999:
        return im
    if a <= 0.001:
        return None
    im = im.copy()
    im.putalpha(im.getchannel('A').point(lambda v: int(v * a)))
    return im


def blit(canvas, im, x, y, a=1.0):
    if im is None:
        return
    im = fade(im, a)
    if im is None:
        return
    x, y = int(round(x)), int(round(y))
    w, h = im.size
    sx0, sy0 = max(0, -x), max(0, -y)
    sx1, sy1 = min(w, W - x), min(h, H - y)
    if sx1 <= sx0 or sy1 <= sy0:
        return
    if (sx0, sy0, sx1, sy1) != (0, 0, w, h):
        im = im.crop((sx0, sy0, sx1, sy1))
    canvas.alpha_composite(im, (x + sx0, y + sy0))


def blit_c(canvas, im, cx, cy, a=1.0):
    if im is not None:
        blit(canvas, im, cx - im.width / 2, cy - im.height / 2, a)


def ss_canvas(w, h):
    return Image.new('RGBA', (w * SS, h * SS), (0, 0, 0, 0))


def ss_down(im):
    return im.resize((im.width // SS, im.height // SS), Image.LANCZOS)


_txt_cache = {}


def txt(text, size, fill, stroke=0, stroke_fill=(255, 255, 255)):
    key = (text, size, fill, stroke, stroke_fill)
    if key in _txt_cache:
        return _txt_cache[key]
    f = font(size * SS)
    d = ImageDraw.Draw(Image.new('RGBA', (1, 1)))
    l, t_, r, b = d.textbbox((0, 0), text, font=f, stroke_width=stroke * SS)
    im = Image.new('RGBA', (r - l + 4 * SS, b - t_ + 4 * SS), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((-l + 2 * SS, -t_ + 2 * SS), text, font=f, fill=fill,
                            stroke_width=stroke * SS, stroke_fill=stroke_fill)
    im = ss_down(im)
    _txt_cache[key] = im
    return im


_emoji_cache = {}


def emoji(ch, size):
    key = (ch, size)
    if key not in _emoji_cache:
        f = ImageFont.truetype(EMOJI, 109)
        im = Image.new('RGBA', (160, 160), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((10, 10), ch, font=f, embedded_color=True)
        im = im.crop(im.getbbox())
        s = size / max(im.size)
        _emoji_cache[key] = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.LANCZOS)
    return _emoji_cache[key]


def wrap(text, f, maxw):
    lines, cur = [], ''
    for chr_ in text:
        if chr_ == '\n':
            lines.append(cur)
            cur = ''
            continue
        if f.getlength(cur + chr_) > maxw and cur and chr_ not in '，。！？、…」』）：；～—':
            lines.append(cur)
            cur = chr_
        else:
            cur += chr_
    if cur:
        lines.append(cur)
    return lines


def rrect(d, box, r, **kw):
    d.rounded_rectangle([int(v) for v in box], radius=int(r), **kw)


# ───────────────────────── 素材 ─────────────────────────
class Assets:
    def __init__(self):
        self.sprites = {}
        for who, name in (('A', 'clau'), ('B', 'claudette')):
            self.sprites[who] = {}
            for fn in os.listdir(os.path.join(ROOT, 'assets', 'sprites')):
                if fn.startswith(name + '_'):
                    e = fn[len(name) + 1:-4]
                    im = Image.open(os.path.join(ROOT, 'assets', 'sprites', fn)).convert('RGBA')
                    s = SPRITE_H[who] / im.height
                    self.sprites[who][e] = im.resize((int(im.width * s), SPRITE_H[who]), Image.LANCZOS)
        # 头顶位置（相对立绘中心 x、立绘顶 y）：气泡尾巴指向这里；小表情放在 emote 位置
        self.head = {'A': (2, 22), 'B': (4, 12)}
        self.emote_at = {'A': (92, 52), 'B': (89, 44)}
        self.bg_light, self.bg_dark = self._bg(False), self._bg(True)
        self.flowers = self._flowers()
        self.panel = {False: self._panel(False), True: self._panel(True)}
        self.shadow = self._shadow()
        self.tiles = {}
        self.vignette = self._vignette()
        self.coin = {'heads': self._coin('正'), 'tails': self._coin('反')}

    # 背景
    def _bg(self, dark):
        top, bot = ((255, 245, 232), (250, 224, 202)) if not dark else ((58, 46, 82), (24, 20, 38))
        im = Image.new('RGB', (W, H))
        d = ImageDraw.Draw(im)
        for y in range(H):
            u = y / H
            d.line([(0, y), (W, y)], fill=tuple(int(top[i] + (bot[i] - top[i]) * u) for i in range(3)))
        # 淡淡的格纹
        over = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(over)
        c = (255, 255, 255, 38) if not dark else (255, 255, 255, 10)
        for x in range(-H, W, 46):
            od.line([(x, 0), (x + H, H)], fill=c, width=2)
        im = im.convert('RGBA')
        im.alpha_composite(over)
        if dark:
            im.alpha_composite(self._vignette_img(170))
        return im

    def _vignette_img(self, strength):
        v = Image.new('L', (W // 4, H // 4), 0)
        d = ImageDraw.Draw(v)
        d.ellipse([W // 4 * 0.04, H // 4 * 0.06, W // 4 * 0.96, H // 4 * 0.94], fill=255)
        v = v.filter(ImageFilter.GaussianBlur(14)).resize((W, H), Image.BILINEAR)
        a = ImageOps.invert(v).point(lambda p: int(p * strength / 255))
        out = Image.new('RGBA', (W, H), (0, 0, 0, 255))
        out.putalpha(a)
        return out

    def _vignette(self):
        return self._vignette_img(150)

    def _flower_img(self, size, color):
        im = ss_canvas(size, size)
        d = ImageDraw.Draw(im)
        c = size * SS / 2
        for k in range(8):
            ang = k * math.pi / 4
            px, py = c + math.cos(ang) * c * 0.48, c + math.sin(ang) * c * 0.48
            r = c * 0.3
            d.ellipse([px - r, py - r, px + r, py + r], fill=color)
        d.ellipse([c - c * 0.26, c - c * 0.26, c + c * 0.26, c + c * 0.26], fill=(255, 236, 200, color[3]))
        return ss_down(im)

    def _flowers(self):
        rnd = random.Random(3)
        out = []
        for i in range(13):
            size = rnd.choice([26, 34, 44, 56])
            col = rnd.choice([(247, 170, 110, 70), (240, 140, 80, 55), (250, 200, 150, 80)])
            base = self._flower_img(size, col)
            rots = [base.rotate(a, resample=Image.BICUBIC) for a in range(0, 45, 5)]
            out.append(dict(rots=rots, x0=rnd.uniform(0, W), y0=rnd.uniform(20, H - 40), vx=rnd.uniform(6, 16),
                            ph=rnd.uniform(0, 6.28), vr=rnd.uniform(-12, 12)))
        return out

    def _panel(self, dark):
        x0, y0, x1, y1 = PANEL
        m = 24
        w, h = x1 - x0 + 2 * m, y1 - y0 + 2 * m
        sh = Image.new('RGBA', (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle([m, m + 8, w - m, h - m + 8], radius=30, fill=(80, 40, 20, 70))
        sh = sh.filter(ImageFilter.GaussianBlur(10))
        im = ss_canvas(w, h)
        d = ImageDraw.Draw(im)
        fill, border = ((255, 251, 244, 238), (236, 190, 148, 255)) if not dark else ((44, 36, 64, 235), (126, 106, 168, 255))
        rrect(d, [m * SS, m * SS, (w - m) * SS, (h - m) * SS], 30 * SS, fill=fill, outline=border, width=4 * SS)
        rrect(d, [(m + 10) * SS, (m + 10) * SS, (w - m - 10) * SS, (h - m - 10) * SS], 22 * SS,
              outline=border[:3] + (90,), width=2 * SS)
        im = ss_down(im)
        sh.alpha_composite(im)
        return sh

    def _shadow(self):
        im = Image.new('RGBA', (240, 40), (0, 0, 0, 0))
        ImageDraw.Draw(im).ellipse([10, 8, 230, 32], fill=(90, 50, 30, 70))
        return im.filter(ImageFilter.GaussianBlur(5))

    def _coin(self, ch):
        D = 120
        im = ss_canvas(D, D)
        d = ImageDraw.Draw(im)
        s = SS
        d.ellipse([0, 0, D * s - 1, D * s - 1], fill=(214, 150, 40))
        d.ellipse([5 * s, 5 * s, (D - 5) * s, (D - 5) * s], fill=(250, 200, 80))
        d.ellipse([14 * s, 14 * s, (D - 14) * s, (D - 14) * s], outline=(214, 150, 40), width=3 * s)
        f = font(58 * s)
        d.text((D * s / 2, D * s / 2), ch, font=f, fill=(170, 105, 20), anchor='mm')
        return ss_down(im)

    # 牌
    def tile(self, c, n, kind):
        key = (c, n, kind)
        if key in self.tiles:
            return self.tiles[key]
        pad = 6
        w, h = TW + pad * 2, TH + pad * 2 + 4
        im = ss_canvas(w, h)
        d = ImageDraw.Draw(im)
        s = SS
        body = [pad * s, pad * s, (pad + TW) * s, (pad + TH) * s]
        # 阴影
        rrect(d, [body[0], body[1] + 4 * s, body[2], body[3] + 4 * s], 10 * s, fill=(60, 30, 20, 70))
        if c == 'black':
            fill, border, numc, light = (48, 43, 46), (22, 19, 21), (255, 255, 255), (150, 146, 150)
        else:
            fill, border, numc, light = (255, 252, 245), (196, 182, 168), (48, 43, 46), (196, 186, 176)
        rrect(d, body, 10 * s, fill=fill, outline=border, width=2 * s)
        if kind == 'back':
            cx, cy = (body[0] + body[2]) / 2, (body[1] + body[3]) / 2
            rr = 15 * s
            pc = (240, 150, 80) if c == 'black' else (244, 160, 95)
            for k in range(8):
                a = k * math.pi / 4
                px, py = cx + math.cos(a) * rr * 0.62, cy + math.sin(a) * rr * 0.62
                d.ellipse([px - 5 * s, py - 5 * s, px + 5 * s, py + 5 * s], fill=pc)
            d.ellipse([cx - 4.5 * s, cy - 4.5 * s, cx + 4.5 * s, cy + 4.5 * s], fill=(255, 230, 190))
            rrect(d, [body[0] + 6 * s, body[1] + 6 * s, body[2] - 6 * s, body[3] - 6 * s], 7 * s,
                  outline=pc + (120,), width=s)
        else:
            col = numc if kind == 'revealed' else light
            d.text(((body[0] + body[2]) / 2, (body[1] + body[3]) / 2 + 2 * s), str(n), font=font(40 * s),
                   fill=col, anchor='mm')
            if kind == 'veiled':
                rrect(d, [body[0] + 5 * s, body[1] + 5 * s, body[2] - 5 * s, body[3] - 5 * s], 7 * s,
                      outline=light + (160,), width=s)
            if kind == 'revealed':
                rrect(d, [body[0] - 1 * s, body[1] - 1 * s, body[2] + 1 * s, body[3] + 1 * s], 11 * s,
                      outline=GOLD, width=3 * s)
        im = ss_down(im)
        self.tiles[key] = im
        return im

    def glow(self):
        if 'glow' not in self.tiles:
            im = Image.new('RGBA', (TW + 60, TH + 60), (0, 0, 0, 0))
            ImageDraw.Draw(im).rounded_rectangle([18, 18, TW + 42, TH + 42], radius=16, fill=(255, 214, 110, 200))
            self.tiles['glow'] = im.filter(ImageFilter.GaussianBlur(9))
        return self.tiles['glow']

    def ring(self, who):
        key = ('ring', who)
        if key not in self.tiles:
            w, h = TW + 22, TH + 22
            im = ss_canvas(w, h)
            rrect(ImageDraw.Draw(im), [3 * SS, 3 * SS, (w - 3) * SS, (h - 3) * SS], 14 * SS, outline=COL[who], width=4 * SS)
            self.tiles[key] = ss_down(im)
        return self.tiles[key]


A_ = None


def assets():
    global A_
    if A_ is None:
        A_ = Assets()
    return A_


# ───────────────────────── 气泡 / 字幕 / 徽章 ─────────────────────────
_bubble_cache = {}


def bubble_img(o, head_x, head_y):
    key = (id(o), int(head_x), int(head_y))
    if key in _bubble_cache:
        return _bubble_cache[key]
    who, kind, text, maxw = o['who'], o['kind'], o['text'], o['maxw']
    f = font(23)
    lines = wrap(text, f, maxw - 36)
    lh = 32
    tw = max(f.getlength(l) for l in lines)
    bw = int(max(tw + 36, 150))
    bh = int(len(lines) * lh + 30)
    tail = 22
    x = min(max(head_x - bw / 2, 10), W - 10 - bw)
    y = head_y - 14 - tail - bh
    y = max(y, 8)
    pad = 26
    cw, ch = bw + 2 * pad, int(head_y - y) + 2 * pad
    im = ss_canvas(cw, ch)
    d = ImageDraw.Draw(im)
    s = SS
    bx0, by0, bx1, by1 = pad * s, pad * s, (pad + bw) * s, (pad + bh) * s
    hx = (head_x - x + pad) * s
    hy = (head_y - y + pad - 6) * s
    tx = min(max(hx, bx0 + 30 * s), bx1 - 30 * s)
    if kind == 'say':
        fill = (255, 255, 255, 248)
        line = (110, 78, 60, 255)
        # 尾巴
        tri = [(tx - 14 * s, by1 - 4 * s), (tx + 14 * s, by1 - 4 * s), (hx * 0.35 + tx * 0.65, by1 + tail * s)]
        d.polygon(tri, fill=fill, outline=line)
        d.line([tri[0], tri[2], tri[1]], fill=line, width=3 * s)
        rrect(d, [bx0, by0, bx1, by1], 20 * s, fill=fill, outline=line, width=3 * s)
        d.polygon([(tri[0][0] + 3 * s, by1 - 6 * s), (tri[1][0] - 3 * s, by1 - 6 * s), (tri[2][0], tri[2][1] - 5 * s)], fill=fill)
        tcol = (70, 48, 38)
    else:
        fill = (255, 246, 236, 242) if who == 'A' else (255, 240, 240, 242)
        line = (176, 140, 170, 255)
        r = 15 * s
        bumps = []
        nx = max(3, int((bx1 - bx0) / (2 * r * 0.95)))
        ny = max(2, int((by1 - by0) / (2 * r * 0.95)))
        for i in range(nx + 1):
            xx = bx0 + (bx1 - bx0) * i / nx
            bumps += [(xx, by0), (xx, by1)]
        for j in range(ny + 1):
            yy = by0 + (by1 - by0) * j / ny
            bumps += [(bx0, yy), (bx1, yy)]
        for (cx, cy) in bumps:
            d.ellipse([cx - r - 2.5 * s, cy - r - 2.5 * s, cx + r + 2.5 * s, cy + r + 2.5 * s], fill=line)
        rrect(d, [bx0 - 2.5 * s, by0 - 2.5 * s, bx1 + 2.5 * s, by1 + 2.5 * s], 8 * s, fill=line)
        for (cx, cy) in bumps:
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=fill)
        rrect(d, [bx0, by0, bx1, by1], 8 * s, fill=fill)
        # 往头顶飘的小泡泡
        for k, rad in enumerate((9, 6, 4)):
            u = (k + 1) / 4
            cx = tx + (hx - tx) * u
            cy = by1 + r + (hy - by1 - r) * u
            d.ellipse([cx - (rad + 2) * s, cy - (rad + 2) * s, cx + (rad + 2) * s, cy + (rad + 2) * s], fill=line)
            d.ellipse([cx - rad * s, cy - rad * s, cx + rad * s, cy + rad * s], fill=fill)
        tcol = (96, 72, 104)
    fs = font(23 * s)
    for i, l in enumerate(lines):
        d.text((bx0 + 18 * s, by0 + (16 + i * lh) * s), l, font=fs, fill=tcol)
    im = ss_down(im)
    # 名字签
    label = NAMES[who] + ('  · 心声' if kind == 'think' else '')
    tag = txt(label, 15, (255, 255, 255))
    tg = Image.new('RGBA', (tag.width + 18, tag.height + 6), (0, 0, 0, 0))
    ImageDraw.Draw(tg).rounded_rectangle([0, 0, tg.width - 1, tg.height - 1], radius=tg.height // 2,
                                         fill=COL[who] if kind == 'say' else (150, 118, 150))
    tg.alpha_composite(tag, (9, 3))
    im.alpha_composite(tg, (pad + 14, max(0, pad - tg.height // 2 - 2)))
    res = (im, x - pad, y - pad)
    _bubble_cache[key] = res
    return res


_cap_cache = {}


def caption_img(text):
    if text in _cap_cache:
        return _cap_cache[text]
    f = font(21)
    lines = wrap(text, f, 600)
    w, h = 680, 24 + len(lines) * 30 + 16
    im = ss_canvas(w, h)
    d = ImageDraw.Draw(im)
    rrect(d, [0, 0, w * SS - 1, h * SS - 1], 16 * SS, fill=(52, 36, 30, 222))
    for i, l in enumerate(lines):
        d.text((24 * SS, (26 + i * 30) * SS), l, font=font(21 * SS), fill=(255, 244, 232))
    im = ss_down(im)
    tag = txt('发牌员', 14, (255, 230, 200))
    im.alpha_composite(emoji('🃏', 18), (12, 5))
    im.alpha_composite(tag, (34, 4))
    _cap_cache[text] = im
    return im


_pill_cache = {}


def pill(text, size, fg, bg, border=None, padx=12, pady=4):
    key = (text, size, fg, bg, border)
    if key in _pill_cache:
        return _pill_cache[key]
    t = txt(text, size, fg)
    w, h = t.width + 2 * padx, t.height + 2 * pady
    im = ss_canvas(w, h)
    rrect(ImageDraw.Draw(im), [0, 0, w * SS - 1, h * SS - 1], h * SS // 2, fill=bg,
          outline=border, width=2 * SS if border else 0)
    im = ss_down(im)
    im.alpha_composite(t, (padx, pady))
    _pill_cache[key] = im
    return im


def badge_img(num, who, state):
    key = ('badge', num, who, state)
    if key in _pill_cache:
        return _pill_cache[key]
    # 提问时：白底 + 猜的人的颜色描边；结果：绿 = 猜中，红 = 猜错
    if state == 'ask':
        bg, fg, ol, label = (255, 255, 255), COL[who], COL[who], f'{num}?'
    elif state == 'ok':
        bg, fg, ol, label = (84, 172, 96), (255, 255, 255), (255, 255, 255), f'{num} ✓'
    else:
        bg, fg, ol, label = (214, 70, 60), (255, 255, 255), (255, 255, 255), f'{num} ✗'
    t = txt(label, 22, fg)
    w, h = max(44, t.width + 20), 40
    im = ss_canvas(w, h)
    d = ImageDraw.Draw(im)
    rrect(d, [0, 0, w * SS - 1, h * SS - 1], 20 * SS, fill=bg, outline=ol, width=3 * SS)
    im = ss_down(im)
    im.alpha_composite(t, ((w - t.width) // 2, (h - t.height) // 2))
    _pill_cache[key] = im
    return im


# ───────────────────────── 每帧 ─────────────────────────
class Renderer:
    def __init__(self, T):
        self.T = T
        self.A = assets()
        self.by_type = {}
        for o in T.overlays:
            self.by_type.setdefault(o['type'], []).append(o)

    def active(self, type_, t):
        return [o for o in self.by_type.get(type_, []) if o['t0'] <= t < o['t1']]

    # 角色
    def char_state(self, who, t):
        ch = self.T.chars[who]
        x = ch.x.at(t)
        oy = 1.6 * math.sin(2 * math.pi * t / 3.4 + (0 if who == 'A' else 1.7))
        ox = 0.0
        for a, b in ch.speaking:
            if a <= t < b:
                oy -= 3.2 * abs(math.sin(2 * math.pi * 2.6 * (t - a)))
        for h0 in ch.hops:
            u = (t - h0) / 0.38
            if 0 <= u <= 1:
                oy -= 16 * math.sin(math.pi * u)
        for s0 in ch.shakes:
            u = (t - s0) / 0.45
            if 0 <= u <= 1:
                ox += 7 * math.sin(2 * math.pi * 5 * u) * (1 - u)
        spr = self.A.sprites[who].get(ch.expr.at(t)) or self.A.sprites[who]['neutral']
        top = FLOOR - spr.height + oy
        return x + ox, top, spr

    def head(self, who, t):
        x, top, spr = self.char_state(who, t)
        hx, hy = self.A.head[who]
        return x + hx, top + hy

    def frame(self, t):
        T, A = self.T, self.A
        dark = T.dark.at(t)
        if dark <= 0.001:
            canvas = A.bg_light.copy()
        elif dark >= 0.999:
            canvas = A.bg_dark.copy()
        else:
            canvas = Image.blend(A.bg_light, A.bg_dark, dark)
        self.draw_flowers(canvas, t, dark)
        for who in 'AB':
            x, top, spr = self.char_state(who, t)
            blit_c(canvas, A.shadow, self.T.chars[who].x.at(t), FLOOR - 4)
            blit(canvas, spr, x - spr.width / 2, top)
        ba = T.board_alpha.at(t)
        if ba > 0.01:
            self.draw_board(canvas, t, ba, dark)
        self.draw_tiles(canvas, t)
        self.draw_badges(canvas, t)
        self.draw_sparkles(canvas, t)
        self.draw_emotes(canvas, t)
        for o in self.active('rps', t):
            self.draw_rps(canvas, o, t)
        for o in self.active('coin', t):
            self.draw_coin(canvas, o, t)
        for o in self.active('suspense', t):
            u = min(1, (t - o['t0']) / 0.3, (o['t1'] - t) / 0.2)
            blit(canvas, A.vignette, 0, 0, 0.9 * clamp01(u))
        self.draw_bubbles(canvas, t)
        for o in self.active('caption', t):
            a = min(1, (t - o['t0']) / 0.25, (o['t1'] - t) / 0.25)
            im = caption_img(o['text'])
            blit(canvas, im, W / 2 - im.width / 2, H - im.height - 12 + 8 * (1 - clamp01(a)), clamp01(a))
        if ba > 0.01:
            hdr = T.header.at(t)
            if hdr:
                p = pill(hdr, 20, INK, (255, 255, 255, 236), (236, 190, 148))
                blit(canvas, p, W / 2 - p.width / 2, 12, ba)
        for o in self.active('confetti', t):
            self.draw_confetti(canvas, o, t)
        for o in self.active('banner', t):
            self.draw_banner(canvas, o, t)
        for o in self.active('title', t):
            self.draw_title(canvas, o, t)
        return canvas.convert('RGB')

    def draw_flowers(self, canvas, t, dark):
        a = 1.0 - 0.6 * dark
        for f in self.A.flowers:
            x = (f['x0'] + f['vx'] * t) % (W + 120) - 60
            y = f['y0'] + 14 * math.sin(0.35 * t + f['ph'])
            rot = int(((f['vr'] * t) % 45) / 5) % len(f['rots'])
            blit_c(canvas, f['rots'][rot], x, y, a)

    def draw_board(self, canvas, t, ba, dark):
        A, T = self.A, self.T
        if dark <= 0.001:
            p = A.panel[False]
        elif dark >= 0.999:
            p = A.panel[True]
        else:
            p = Image.blend(A.panel[False], A.panel[True], dark)
        blit(canvas, p, PANEL[0] - 24, PANEL[1] - 24, ba)
        dk = dark > 0.5
        # 牌堆、总比分
        b, w_ = T.pool.at(t)
        if b or w_:
            x = PANEL[0] + 24
            lab = txt('牌堆', 16, (230, 220, 240) if dk else (130, 100, 80))
            blit(canvas, lab, x, 150, ba)
            x += lab.width + 8
            for c, cnt in (('black', b), ('white', w_)):
                mini = A.tile(c, 0, 'back').resize((22, 32), Image.LANCZOS)
                blit(canvas, mini, x, 146, ba)
                n = txt(f'×{cnt}', 16, (230, 220, 240) if dk else (110, 82, 64))
                blit(canvas, n, x + 24, 150, ba)
                x += 24 + n.width + 10
        ser = T.series.at(t)
        if ser:
            s_im = txt(ser, 16, (230, 220, 240) if dk else (130, 100, 80))
            blit(canvas, s_im, PANEL[2] - 24 - s_im.width, 150, ba)
        # 行标签
        act = T.active.at(t)
        for who, y in (('A', ROW_Y['A'] - TH / 2 - 52), ('B', ROW_Y['B'] + TH / 2 + 30)):
            n_hidden = self.hidden_count(who, t)
            label = f'{NAMES[who]} 的牌 · 暗牌 {n_hidden}'
            if act == who:
                im = pill('▶ ' + label, 16, (255, 255, 255), COL[who] + (255,))
            else:
                im = pill(label, 16, COL[who], (255, 255, 255, 220) if not dk else (70, 60, 96, 220), COL[who])
            blit(canvas, im, PANEL[0] + 22, y, ba)
        leg = T.legend.at(t)
        if leg:
            l_im = txt(leg, 14, (200, 190, 220) if dk else (160, 128, 104))
            blit(canvas, l_im, W / 2 - l_im.width / 2, PANEL[3] - 26, ba)

    def hidden_count(self, who, t):
        n = 0
        for tile in self.T.tiles:
            if tile.owner == who and tile.placed_t <= t and tile.revealed_t > t and tile.alpha.at(t) > 0.5:
                n += 1
        return n

    def tile_pos(self, tile, t):
        x, y = tile.x.at(t), tile.y.at(t)
        for s0 in tile.shakes:
            u = (t - s0) / 0.45
            if 0 <= u <= 1:
                x += 6 * math.sin(2 * math.pi * 5 * u) * (1 - u)
        return x, y

    def draw_tiles(self, canvas, t):
        A = self.A
        flying = []
        for tile in self.T.tiles:
            a = tile.alpha.at(t)
            if a <= 0.01:
                continue
            if tile.placed_t > t:
                flying.append(tile)
                continue
            self.draw_tile(canvas, tile, t, a)
        for tile in flying:
            self.draw_tile(canvas, tile, t, tile.alpha.at(t))

    def draw_tile(self, canvas, tile, t, a):
        A = self.A
        x, y = self.tile_pos(tile, t)
        gl = tile.glow.at(t)
        if gl > 0.01:
            blit_c(canvas, A.glow(), x, y, gl * (0.75 + 0.25 * math.sin(t * 6)))
        rg = tile.ring.at(t)
        if rg > 0.01:
            blit_c(canvas, A.ring(tile.ring_who), x, y, rg * (0.7 + 0.3 * math.sin(t * 9)) * a)
        if tile.view == 'god':
            kind = 'veiled' if tile.veil.at(t) > 0.5 else 'revealed'
        else:
            kind = 'back' if tile.face.at(t) < 0.5 else 'revealed'
        im = A.tile(tile.c, tile.n, kind)
        sx = tile.sx.at(t)
        if sx < 0.999:
            im = im.resize((max(1, int(im.width * max(sx, 0.02))), im.height), Image.BILINEAR)
        blit_c(canvas, im, x, y + 2, a)
        # 被排除的数字
        ex = [n for (te, n) in tile.excl if te <= t]
        if ex and tile.revealed_t > t and a > 0.5:
            lab = pill('≠' + ','.join(map(str, ex)), 14, (200, 60, 50), (255, 236, 230, 235))
            yy = y - TH / 2 - 26 if tile.owner == 'A' else y + TH / 2 + 6
            blit(canvas, lab, x - lab.width / 2, yy, a)

    def draw_badges(self, canvas, t):
        for o in self.active('badge', t):
            tile = o['tile']
            x, y = self.tile_pos(tile, t)
            state = 'ask' if t < o['tr'] else ('ok' if o['ok'] else 'no')
            im = badge_img(o['num'], o['who'], state)
            u_in = clamp01((t - o['t0']) / 0.2)
            u_out = clamp01((o['t1'] - t) / 0.25)
            pop = 1 - (1 - u_in) * 10
            by = y + TH / 2 + 30 if tile.owner == 'A' else y - TH / 2 - 30
            by += (1 - u_in) * (10 if tile.owner == 'A' else -10)
            if state != 'ask' and t - o['tr'] < 0.15:
                im = im.resize((int(im.width * 1.15), int(im.height * 1.15)), Image.BILINEAR)
            blit_c(canvas, im, x, by, min(u_in, u_out))

    def draw_sparkles(self, canvas, t):
        for o in self.active('sparkle', t):
            x, y = self.tile_pos(o['tile'], t)
            u = (t - o['t0']) / (o['t1'] - o['t0'])
            d = ImageDraw.Draw(canvas)
            for k in range(10):
                ang = k * 2 * math.pi / 10 + 0.3
                r = 30 + 55 * ease(u)
                px, py = x + math.cos(ang) * r, y + math.sin(ang) * r * 1.2
                sz = 9 * (1 - u) + 2
                col = (255, 214, 90, 255) if k % 2 else (255, 255, 255, 255)
                d.polygon([(px, py - sz), (px + sz * 0.3, py - sz * 0.3), (px + sz, py), (px + sz * 0.3, py + sz * 0.3),
                           (px, py + sz), (px - sz * 0.3, py + sz * 0.3), (px - sz, py), (px - sz * 0.3, py - sz * 0.3)],
                          fill=col)

    EMO = {'exclaim': '❗', 'question': '❓', 'sweat': '💦', 'anger': '💢', 'sparkle': '✨', 'note': '🎵',
           'heart': '💗'}

    def draw_emotes(self, canvas, t):
        for o in self.active('emote', t):
            who = o['who']
            x, top, spr = self.char_state(who, t)
            ex, ey = self.A.emote_at[who]
            u_in = clamp01((t - o['t0']) / 0.18)
            u_out = clamp01((o['t1'] - t) / 0.3)
            if o['kind'] == 'dots':
                im = txt('…', 46, (110, 80, 70), 3)
            else:
                im = emoji(self.EMO[o['kind']], 46)
            bob = 3 * math.sin((t - o['t0']) * 8)
            blit_c(canvas, im, x + ex, top + ey - 12 * (1 - u_in) + bob, min(u_in, u_out))

    def draw_bubbles(self, canvas, t):
        for o in self.active('bubble', t):
            # 气泡位置在这句开始时定下来，说话时的上下浮动不带着气泡跑
            who = o['who']
            spr = self.A.sprites[who]['neutral']
            hx = self.T.chars[who].x.at(o['t0']) + self.A.head[who][0]
            hy = FLOOR - spr.height + self.A.head[who][1]
            im, bx, by = bubble_img(o, hx, hy)
            a = min(1, (t - o['t0']) / 0.15, (o['t1'] - t) / 0.18)
            blit(canvas, im, bx, by + 6 * (1 - clamp01(a)), clamp01(a))

    def draw_rps(self, canvas, o, t):
        HANDS = {'rock': '✊', 'paper': '✋', 'scissors': '✌'}
        for tw, w in o['words']:
            if tw <= t < tw + 0.6 and t < o['reveal']:
                u = clamp01((t - tw) / 0.15)
                im = txt(w, int(54 + 14 * (1 - u)), (240, 120, 50), 4)
                blit_c(canvas, im, W / 2, 150, clamp01((tw + 0.6 - t) / 0.2) if t > tw + 0.4 else 1)
        for who, hx, key in (('A', 596, 'a'), ('B', 684, 'b')):
            if t < o['reveal']:
                im = emoji('✊', 96)
                k = sum(1 for tw, _ in o['words'] if tw <= t)
                ph = (t - o['t0']) * 7.5
                oy = -16 * abs(math.sin(ph))
            else:
                u = clamp01((t - o['reveal']) / 0.18)
                im = emoji(HANDS[o[key]], int(96 + 30 * (1 - abs(1 - 2 * u)) * (u < 1)))
                oy = 0
            if who == 'A':
                im = ImageOps.mirror(im)
            a = clamp01((t - o['t0']) / 0.2) * clamp01((o['t1'] - t) / 0.3)
            blit_c(canvas, im, hx, 455 + oy, a)
        if t >= o['reveal'] + 0.6:
            u = clamp01((t - o['reveal'] - 0.6) / 0.15)
            st = txt('平局！', int(76 + 40 * (1 - u)), (214, 60, 50), 5)
            st = st.rotate(10, resample=Image.BICUBIC, expand=True)
            blit_c(canvas, st, W / 2, 170, clamp01((o['t1'] - t) / 0.3))

    def draw_coin(self, canvas, o, t):
        u = t - o['t0']
        res = o['result']
        start, apex, land = (808, 480), (690, 130), (640, 470)
        if u < 0.25:
            x, y, ang = start[0], start[1], 0.0
        elif u < 2.45:
            v = (u - 0.25) / 2.2
            x = start[0] + (land[0] - start[0]) * v
            y = (1 - v) ** 2 * start[1] + 2 * (1 - v) * v * (apex[1] - 160) + v ** 2 * land[1]
            ang = 2 * math.pi * 7.0 * v
        else:
            x, y = land
            b = u - 2.45
            y -= 14 * abs(math.sin(b * 9)) * math.exp(-b * 5)
            ang = 0.0
        c = math.cos(ang)
        face = res if c >= 0 else ('tails' if res == 'heads' else 'heads')
        im = self.A.coin[face]
        wdt = max(8, int(im.width * abs(c)))
        im = im.resize((wdt, im.height), Image.BILINEAR)
        a = clamp01((o['t1'] - t) / 0.4)
        blit_c(canvas, im, x, y, a)
        if u >= 2.7:
            k = clamp01((u - 2.7) / 0.2)
            lab = txt('正面！' if res == 'heads' else '反面！', int(64 + 20 * (1 - k)), (226, 150, 30), 5)
            blit_c(canvas, lab, W / 2, 330, a)
        if u >= 3.0:
            k = clamp01((u - 3.0) / 0.2)
            lab = pill('Clau 先手', 24, (255, 255, 255), COL['A'] + (255,))
            blit_c(canvas, lab, W / 2, 575 + 10 * (1 - k), a * k)

    def draw_confetti(self, canvas, o, t):
        rnd = random.Random(o['seed'])
        d = ImageDraw.Draw(canvas)
        u = t - o['t0']
        cols = [(240, 132, 52), (222, 78, 62), (255, 208, 90), (120, 190, 140), (140, 170, 240), (255, 255, 255)]
        for i in range(110):
            x0 = rnd.uniform(200, 1080)
            vx = rnd.uniform(-120, 120)
            vy = rnd.uniform(-520, -260)
            delay = rnd.uniform(0, 0.25)
            col = rnd.choice(cols)
            sz = rnd.uniform(5, 10)
            spin = rnd.uniform(4, 10)
            tt = u - delay
            if tt < 0:
                continue
            x = x0 + vx * tt
            y = 420 + vy * tt + 420 * tt * tt
            if y > H + 20:
                continue
            ang = spin * tt
            cs, sn = math.cos(ang) * sz, math.sin(ang) * sz * 0.5
            d.polygon([(x - cs, y - sn), (x + sn, y - cs * 0.6), (x + cs, y + sn), (x - sn, y + cs * 0.6)], fill=col)

    def draw_banner(self, canvas, o, t):
        u_in = clamp01((t - o['t0']) / 0.35)
        u_out = clamp01((o['t1'] - t) / 0.35)
        x_off = -W * (1 - ease(u_in)) + W * (1 - ease(u_out))
        key = ('banner', o['text'], o['who'])
        if key not in _pill_cache:
            bw, bh = W, 130
            im = Image.new('RGBA', (bw, bh), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            c = COL[o['who']]
            d.rectangle([0, 14, bw, bh - 14], fill=c + (235,))
            d.rectangle([0, 6, bw, 10], fill=c + (200,))
            d.rectangle([0, bh - 10, bw, bh - 6], fill=c + (200,))
            tx = txt(o['text'], 50, (255, 255, 255), 3, (120, 50, 30))
            cup = emoji('🏆', 64)
            total = cup.width + 16 + tx.width
            im.alpha_composite(cup, (bw // 2 - total // 2, (bh - cup.height) // 2))
            im.alpha_composite(tx, (bw // 2 - total // 2 + cup.width + 16, (bh - tx.height) // 2))
            _pill_cache[key] = im
        blit(canvas, _pill_cache[key], x_off, H / 2 - 65 - 20)

    def draw_title(self, canvas, o, t):
        style = o['style']
        dur = o['t1'] - o['t0']
        u = t - o['t0']
        fin = 0.5 if style != 'end' else 1.0
        a = clamp01(min(u / fin if style != 'main' else 1.0, (o['t1'] - t) / 0.5 if style != 'end' else 1.0))
        key = ('title', o['text'], o['sub'], style)
        if key not in _pill_cache:
            _pill_cache[key] = self.title_img(o)
        im = _pill_cache[key]
        if style == 'chapter':
            dim = Image.new('RGBA', (W, H), (40, 20, 10, 70))
            blit(canvas, dim, 0, 0, a)
            x_off = -60 * (1 - ease(clamp01(u / 0.4))) + 60 * (1 - ease(clamp01((o['t1'] - t) / 0.4)))
            blit(canvas, im, x_off, 0, a)
        else:
            blit(canvas, im, 0, 0, a)

    def title_img(self, o):
        style = o['style']
        im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        if style == 'main':
            im = self.A.bg_light.copy()
            for i, (c, n) in enumerate([('black', 4), ('white', 7), ('black', 11), ('white', 0), ('black', 9), ('white', 2)]):
                tl = self.A.tile(c, n, 'revealed' if i % 2 else 'back').resize((84, 120), Image.LANCZOS)
                tl = tl.rotate([-12, 8, -5, 10, -8, 6][i], resample=Image.BICUBIC, expand=True)
                im.alpha_composite(tl, (int(W / 2 - 330 + i * 120), 470 + (i % 2) * 24))
            ti = txt(o['text'], 108, (240, 128, 50), 6, (255, 255, 255))
            im.alpha_composite(ti, (W // 2 - ti.width // 2, 150))
            sb = txt(o['sub'], 32, (150, 96, 70))
            im.alpha_composite(sb, (W // 2 - sb.width // 2, 330))
            for who, x in (('A', 250), ('B', 1030)):
                spr = self.A.sprites[who]['happy' if who == 'A' else 'smug']
                s = 0.62
                sp = spr.resize((int(spr.width * s), int(spr.height * s)), Image.LANCZOS)
                im.alpha_composite(sp, (int(x - sp.width / 2), H - sp.height - 10))
        elif style == 'chapter':
            band = Image.new('RGBA', (W, 190), (255, 248, 238, 240))
            bd = ImageDraw.Draw(band)
            bd.rectangle([0, 0, W, 6], fill=(240, 132, 52, 255))
            bd.rectangle([0, 184, W, 190], fill=(240, 132, 52, 255))
            ti = txt(o['text'], 70, (240, 120, 50), 4, (255, 255, 255))
            band.alpha_composite(ti, (W // 2 - ti.width // 2, 22))
            if o['sub']:
                sb = txt(o['sub'], 28, (130, 90, 70))
                band.alpha_composite(sb, (W // 2 - sb.width // 2, 128))
            im.alpha_composite(band, (0, H // 2 - 95))
        elif style == 'dark':
            im = Image.new('RGBA', (W, H), (10, 8, 16, 255))
            ti = txt(o['text'], 92, (255, 240, 225), 0)
            im.alpha_composite(ti, (W // 2 - ti.width // 2, 250))
            sb = txt(o['sub'], 30, (190, 175, 210))
            im.alpha_composite(sb, (W // 2 - sb.width // 2, 390))
        elif style == 'end':
            im = self.A.bg_light.copy()
            ti = txt(o['text'], 130, (240, 128, 50), 6, (255, 255, 255))
            im.alpha_composite(ti, (W // 2 - ti.width // 2, 120))
            y = 330
            for line in o['sub'].split('\n'):
                sb = txt(line, 26, (130, 92, 70))
                im.alpha_composite(sb, (W // 2 - sb.width // 2, y))
                y += 44
            for who, x, e in (('A', 200, 'happy'), ('B', 1080, 'happy')):
                spr = self.A.sprites[who][e]
                s = 0.55
                sp = spr.resize((int(spr.width * s), int(spr.height * s)), Image.LANCZOS)
                im.alpha_composite(sp, (int(x - sp.width / 2), H - sp.height - 10))
        return im
