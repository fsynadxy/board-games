"""立绘：身体用用户给的原图（边缘干净），脸用 Nano Banana 2.1 生成的表情差分，对齐后羽化贴上。

- Clau 原图自带透明通道。
- Claudette 原图是白底：从四周泛洪 + 去掉头发缝/两脚之间的白色口袋，再在边缘按白底反解颜色去白边。
- NB 输出是 843×1264（与原图同构图），放大回 1024×1536 后在脸部区域做小范围对齐搜索。
"""
from collections import deque

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

EXPRS = {'clau': ['neutral', 'smile', 'happy', 'think', 'surprise', 'troubled', 'determined'],
         'claudette': ['neutral', 'smug', 'happy', 'think', 'surprise', 'pout', 'flustered']}
# 头发缝、两脚之间被包住的白底（原图坐标）
POCKETS = [(252, 499), (219, 314), (824, 673), (530, 1375), (175, 645), (834, 1038), (115, 843), (221, 811), (899, 837)]


def load_nb(who, n, size):
    im = Image.open(f'assets/nb/{who}_{n}_green.png').convert('RGB').resize(size, Image.LANCZOS)
    return np.asarray(im).astype(np.float32)


def body(who):
    if who == 'clau':
        im = Image.open('assets/src/clau.png').convert('RGBA')
        return np.asarray(im).astype(np.float32)
    im = Image.open('assets/src/claudette.png').convert('RGB')
    a = np.asarray(im).astype(np.float32)
    near = (a.min(axis=2) > 232) & ((a.max(axis=2) - a.min(axis=2)) < 22)
    mark = Image.fromarray((near * 255).astype(np.uint8), 'L').copy()
    w, h = mark.size
    for x in range(0, w, 8):
        for y in (0, h - 1):
            if mark.getpixel((x, y)) == 255:
                ImageDraw.floodfill(mark, (x, y), 128)
    for y in range(0, h, 8):
        for x in (0, w - 1):
            if mark.getpixel((x, y)) == 255:
                ImageDraw.floodfill(mark, (x, y), 128)
    pure = (a.min(axis=2) > 246) & ((a.max(axis=2) - a.min(axis=2)) < 10)
    pm = Image.fromarray((pure * 255).astype(np.uint8), 'L').copy()
    for (x, y) in POCKETS:
        sub = pure[max(0, y - 40):y + 40, max(0, x - 40):x + 40]
        ys, xs = np.nonzero(sub)
        i = np.argmin((ys - 40) ** 2 + (xs - 40) ** 2)
        px, py = int(max(0, x - 40) + xs[i]), int(max(0, y - 40) + ys[i])
        if pm.getpixel((px, py)) == 255:
            ImageDraw.floodfill(pm, (px, py), 100)
    bg = (np.asarray(mark) == 128) | (np.asarray(pm) == 100)
    # 边缘带：按「有多不白」给软透明度，再按白底反解颜色
    bgi = Image.fromarray((bg * 255).astype(np.uint8), 'L')
    band = (np.asarray(bgi.filter(ImageFilter.MaxFilter(7))) > 0) & ~bg
    soft = np.clip((248 - a.min(axis=2)) / 80, 0, 1)
    alpha = np.where(bg, 0.0, np.where(band, soft, 1.0))
    F = (a - (1 - alpha[..., None]) * 255) / np.maximum(alpha[..., None], 0.06)
    return np.dstack([F.clip(0, 255), alpha * 255])


def face_box(who, base_nb):
    acc = np.zeros(base_nb.shape[:2], np.float32)
    for n in EXPRS[who][1:]:
        v = load_nb(who, n, (base_nb.shape[1], base_nb.shape[0]))
        acc += (np.abs(v - base_nb).mean(axis=2) > 40)
    H, W = acc.shape
    acc[int(H * 0.55):] = 0
    ys, xs = np.nonzero(acc >= 2)
    x0, x1 = np.percentile(xs, [2, 98])
    y0, y1 = np.percentile(ys, [2, 98])
    pad = 34
    return int(x0 - pad), int(y0 - pad), int(x1 + pad), int(y1 + pad)


def best_shift(src, ref, box, rng=10):
    x0, y0, x1, y1 = box
    r = ref[y0:y1, x0:x1, :3]
    best = (1e18, 0, 0)
    for dy in range(-rng, rng + 1, 2):
        for dx in range(-rng, rng + 1, 2):
            s = src[y0 + dy:y1 + dy, x0 + dx:x1 + dx]
            e = float(np.abs(s - r).mean())
            if e < best[0]:
                best = (e, dx, dy)
    e, bx, by = best
    for dy in range(by - 1, by + 2):
        for dx in range(bx - 1, bx + 2):
            s = src[y0 + dy:y1 + dy, x0 + dx:x1 + dx]
            e2 = float(np.abs(s - r).mean())
            if e2 < best[0]:
                best = (e2, dx, dy)
    return best


def main():
    for who, names in EXPRS.items():
        b = body(who)
        H, W = b.shape[:2]
        base = load_nb(who, 'neutral', (W, H))
        box = face_box(who, base)
        err, dx, dy = best_shift(base, b, box)
        print(who, 'face box', box, 'shift', (dx, dy), 'err %.1f' % err)
        m = Image.new('L', (W, H), 0)
        ImageDraw.Draw(m).ellipse(box, fill=255)
        mask = np.asarray(m.filter(ImageFilter.GaussianBlur(22))).astype(np.float32)[..., None] / 255
        outs = {}
        for n in names:
            v = load_nb(who, n, (W, H))
            v = np.roll(np.roll(v, -dy, 0), -dx, 1)
            rgb = b[..., :3] * (1 - mask) + v * mask
            outs[n] = np.dstack([rgb, b[..., 3]]).clip(0, 255).astype(np.uint8)
        alpha = outs['neutral'][..., 3]
        ys, xs = np.nonzero(alpha > 8)
        crop = (xs.min() - 4, ys.min() - 4, xs.max() + 5, ys.max() + 5)
        for n, o in outs.items():
            Image.fromarray(o, 'RGBA').crop(crop).save(f'assets/sprites/{who}_{n}.png')
        print(who, 'crop size', (crop[2] - crop[0], crop[3] - crop[1]))


if __name__ == '__main__':
    main()
