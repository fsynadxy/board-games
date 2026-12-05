"""批量生成表情差分：以绿幕中性立绘为底，只改脸。"""
import concurrent.futures as cf
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from nb import edit

BASE = ('Edit only the facial expression of this chibi character (eyes, eyebrows, mouth, blush). '
        'Keep everything else exactly identical: same art style, crayon outline texture, colors, hair, '
        'hair ornaments, outfit, arms, hands, pose, framing, canvas size, and the perfectly flat solid pure '
        'green (#00FF00) background. New expression: ')

EXPR = {
    'clau': {
        'smile': 'a gentle warm closed-mouth smile with softly curved eyes, like a kind older sister',
        'happy': 'a bright joyful open-mouth smile, eyes closed in happy upturned arcs, cheeks blushing',
        'think': 'a thoughtful pondering look: eyes glancing up to the side, lips slightly pursed, faint concentration',
        'surprise': 'surprised: wide round eyes, raised eyebrows, small round open mouth',
        'troubled': 'troubled and a little sad: worried upturned eyebrows, small downturned mouth, slightly teary eyes',
        'determined': 'confident and determined: sharp focused eyes, firm eyebrows, a slight knowing smile',
    },
    'claudette': {
        'smug': 'a smug confident smirk: half-lidded eyes, one corner of the mouth raised',
        'happy': 'a rare, small but genuine happy smile with softened eyes and a light blush',
        'think': 'calm and calculating: narrowed focused eyes, flat straight mouth',
        'surprise': 'surprised: wide eyes, raised eyebrows, small open mouth',
        'pout': 'stubborn pouting: puffed cheeks, frowning eyebrows, lips pushed out, a bit annoyed',
        'flustered': 'embarrassed and flustered: strong blush across the cheeks, wavy embarrassed mouth, eyes looking away',
    },
}


def job(who, name, desc):
    out = f'assets/nb/{who}_{name}_green.png'
    if os.path.exists(out):
        return out, 'cached'
    return edit(f'assets/nb/{who}_neutral_green.png', BASE + desc, out)


with cf.ThreadPoolExecutor(3) as ex:
    futs = {ex.submit(job, w, n, d): (w, n) for w, es in EXPR.items() for n, d in es.items()}
    for f in cf.as_completed(futs):
        try:
            print(futs[f], f.result())
        except Exception as e:
            print(futs[f], 'FAILED', e)
