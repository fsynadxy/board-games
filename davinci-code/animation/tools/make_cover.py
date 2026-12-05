"""给 NB 生成的封面插画排上标题，输出 1920×1080。"""
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONT = 'assets/fonts/LXGWWenKai-Medium.ttf'
W, H = 1920, 1080


def fit(src):
    im = Image.open(src).convert('RGB')
    s = H / im.height
    im = im.resize((round(im.width * s), H), Image.LANCZOS)
    x0 = (im.width - W) // 2
    return im.crop((x0, 0, x0 + W, H)).convert('RGBA')


def text_layer(text, size, fill, stroke, stroke_fill, shadow=True):
    f = ImageFont.truetype(FONT, size)
    d = ImageDraw.Draw(Image.new('RGBA', (1, 1)))
    l, t, r, b = d.textbbox((0, 0), text, font=f, stroke_width=stroke)
    pad = 40
    im = Image.new('RGBA', (r - l + 2 * pad, b - t + 2 * pad), (0, 0, 0, 0))
    if shadow:
        sh = Image.new('RGBA', im.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).text((pad - l + 6, pad - t + 10), text, font=f, fill=(90, 45, 25, 150),
                                stroke_width=stroke, stroke_fill=(90, 45, 25, 150))
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(8)))
    ImageDraw.Draw(im).text((pad - l, pad - t), text, font=f, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill)
    return im


def pill(text, size, fg, bg, padx=34, pady=12):
    t = text_layer(text, size, fg, 0, fg, shadow=False)
    t = t.crop(t.getbbox())
    w, h = t.width + 2 * padx, t.height + 2 * pady
    S = 3
    im = Image.new('RGBA', (w * S, h * S), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle([0, 0, w * S - 1, h * S - 1], radius=h * S // 2, fill=bg,
                                         outline=(255, 255, 255, 255), width=4 * S)
    im = im.resize((w, h), Image.LANCZOS)
    im.alpha_composite(t, (padx, pady))
    return im


def bubble(text, size):
    t = text_layer(text, size, (70, 45, 35), 0, (70, 45, 35), shadow=False)
    t = t.crop(t.getbbox())
    padx, pady, tail = 30, 18, 34
    w, h = t.width + 2 * padx, t.height + 2 * pady
    S = 3
    im = Image.new('RGBA', ((w + 20) * S, (h + tail + 20) * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    line, fill = (110, 78, 60, 255), (255, 255, 255, 250)
    tri = [(int(w * 0.62) * S, (h - 4) * S), (int(w * 0.80) * S, (h - 4) * S), (int(w * 0.86) * S, (h + tail) * S)]
    d.polygon(tri, fill=fill, outline=line)
    d.line([tri[0], tri[2], tri[1]], fill=line, width=5 * S)
    d.rounded_rectangle([0, 0, w * S, h * S], radius=26 * S, fill=fill, outline=line, width=5 * S)
    d.polygon([(tri[0][0] + 5 * S, (h - 8) * S), (tri[1][0] - 5 * S, (h - 8) * S), (tri[2][0], (h + tail - 9) * S)], fill=fill)
    im = im.resize((w + 20, h + tail + 20), Image.LANCZOS)
    im.alpha_composite(t, (padx, pady))
    return im


def main(src, out, out_raw, with_bubble=False, title_size=190, tag_size=54, top=-18):
    base = fit(src)
    base.convert('RGB').save(out_raw, quality=95)
    title = text_layer('达芬奇密码', title_size, (240, 122, 42), 14, (255, 255, 255))
    base.alpha_composite(title, ((W - title.width) // 2, top))
    tag = pill('AI 姐妹对决 · 三局两胜', tag_size, (255, 255, 255), (214, 92, 52, 255))
    base.alpha_composite(tag, ((W - tag.width) // 2, top + title.height - 44))
    if with_bubble:
        b = bubble('你手里没有黑 8 ！', 58)
        base.alpha_composite(b, (150, 330))
    base.convert('RGB').save(out, quality=95)
    print(out, out_raw)


if __name__ == '__main__':
    # 用法：make_cover.py 插画 带标题输出 无字输出 [标题字号] [副标题字号] [顶部偏移]
    nums = [int(x) for x in sys.argv[4:7]]
    main(sys.argv[1], sys.argv[2], sys.argv[3], False, *nums)
