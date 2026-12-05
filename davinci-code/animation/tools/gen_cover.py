"""用 Nano Banana 2.1 生成视频封面插画（不含文字，标题之后用代码排）。"""
import concurrent.futures as cf
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from nb import generate

REFS = ['assets/src/clau_white.png', 'assets/src/claudette.png']

BASE = (
    'Create a 16:9 YouTube/Bilibili video cover illustration in exactly the same art style as the two reference '
    'images: soft chibi anime, crayon-textured dark brown outlines, warm watercolor-like coloring. '
    'Character 1 (first reference) is Clau, the older sister: long wavy orange hair, big orange flower hair ornament '
    'with black ribbons, cream dress with black and orange panels, holding a small brown book. '
    'Character 2 (second reference) is Claudette, the younger sister: long wavy red-orange hair, orange flower and black '
    'ribbon, white frilly layered dress, barefoot with ankle frills. Keep both outfits and faces faithful to the references. '
    'The two girls are exactly the same height and the same chibi proportions. '
    'Scene: the sisters face each other across a small wooden table playing the tile game "Da Vinci Code": each has a '
    'row of standing black and white number tiles in front of her, backs facing the opponent. '
)
VARIANTS = {
    'v1': ('Clau on the left smiles confidently and points at one of Claudette\'s tiles; Claudette on the right narrows her '
           'eyes with a small smug smile. In the center a single white tile flips in the air, glowing with golden sparkles. '),
    'v2': ('Both girls lean forward toward each other with intense, playful expressions, like a showdown. Between them, '
           'floating above the table, a black tile and a white tile are mid-flip with a soft golden glow and sparkles. '),
    'v3': ('Clau on the left holds a black tile close to her chest with a gentle knowing smile; Claudette on the right '
           'puffs her cheeks stubbornly and slams a white tile face-up on the table, small anger mark. Golden sparkles. '),
}
TAIL = ('Warm cream and orange background with a few soft orange flower motifs and bokeh, cozy lighting. '
        'Place the characters in the lower two thirds and leave the upper-middle area calm and uncluttered for a title '
        'to be added later. Absolutely no text, letters, numbers written as captions, logos or watermarks anywhere in the image '
        '(numbers printed on the tiles themselves are fine).')


def job(name):
    out = f'cover/{name}.png'
    return generate(REFS, BASE + VARIANTS[name] + TAIL, out)


with cf.ThreadPoolExecutor(3) as ex:
    for f in cf.as_completed({ex.submit(job, n): n for n in VARIANTS}):
        try:
            print('ok', f.result())
        except Exception as e:
            print('FAILED', e)
