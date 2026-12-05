#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""假选手：不调用任何模型，只按提示词随便下，用来演练流程和做自检。

从标准输入读发牌员的提示词，往标准输出打印回复。为了检验发牌员和 arena.py 的容错，
它偶尔会在 JSON 外面加几句话或代码块，也偶尔干脆回一句不是 JSON 的话。
"""
import json
import random
import re
import sys


def main():
    text = sys.stdin.read()
    rnd = random.Random()
    if rnd.random() < 0.08:
        print('嗯……让我想想。')          # 故意不合格，考验重试
        return
    if '请最后回复一次 JSON' in text:
        obj = {'table_talk': '打得开心，下次再来。', 'audience_note': '（假选手）终局复盘。'}
    elif '请只回复本回合 JSON' in text:
        me = re.findall(r'轮到你（.*?，编号 ([AB])）', text)[-1]
        opp = 'B' if me == 'A' else 'A'
        theirs = sorted(set(re.findall(rf'({opp}\d+) [黑白]\?【暗】', text)), key=lambda x: int(x[1:]))
        mine = sorted(set(re.findall(rf'({me}\d+) [黑白]\d+【暗】', text)), key=lambda x: int(x[1:]))
        k = rnd.randint(1, min(2, len(theirs)))
        obj = {'guesses': [{'target': t, 'number': rnd.randint(0, 11)} for t in rnd.sample(theirs, k)],
               'table_talk': '试试这张。', 'audience_note': '（假选手）随手一猜。',
               'next_draw': rnd.choice(['black', 'white'])}
        if '【牌堆已空】' in text and mine:
            obj['reveal_if_wrong'] = rnd.choice(mine)
    else:
        obj = {'table_talk': '请多指教。', 'audience_note': '（假选手）开场。', 'next_draw': rnd.choice(['black', 'white'])}
    body = json.dumps(obj, ensure_ascii=False)
    if rnd.random() < 0.3:
        body = f'好的，这是我的回复：\n```json\n{body}\n```'
    print(body)


if __name__ == '__main__':
    main()
