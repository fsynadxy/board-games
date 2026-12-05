# -*- coding: utf-8 -*-
"""《达芬奇密码 · 姐妹对决》剧本 + 分镜。

每一条是一个 cue，按顺序执行。时长由配音长度或动画长度决定。
A = Clau（姐姐，华燕配音），B = Claudette（妹妹，Melo 配音）。
对局数据全部来自三局真实对局记录（game1/2/3-live.md）。

cue 类型：
  title     章节卡           stage     切换站位（stage=两人居中 / board=两边站、中间牌桌）
  say       说出口的台词      think     内心戏（云朵气泡 + 带混响的心声）
  cap       发牌员字幕（不阻塞）  emote     头顶小表情      expr     换表情
  game      开新一局并发牌    turn      更新「第几手 · 轮到谁」
  draw      摸牌             guess     猜牌（ok=是否猜中，slow=慢镜头）
  place     把摸到的牌插回牌列（这一手猜错过就明插，否则暗插）
  win       一局结束          reveal_all 亮出所有暗牌
  rps       石头剪刀布        coin      抛硬币          wait     停顿
"""

A, B = 'A', 'B'


def title(text, sub='', dur=2.6, style='chapter'):
    return dict(k='title', text=text, sub=sub, dur=dur, style=style)


def stage(mode):
    return dict(k='stage', mode=mode)


def say(who, text, e=None, emote=None, tts=None, hop=False, wav=None):
    return dict(k='say', who=who, text=text, e=e, emote=emote, tts=tts, hop=hop, wav=wav)


def think(who, text, e=None, emote=None, tts=None):
    return dict(k='think', who=who, text=text, e=e, emote=emote, tts=tts)


def cap(text, dur=3.4):
    return dict(k='cap', text=text, dur=dur)


def emote(who, kind, dur=1.4):
    return dict(k='emote', who=who, kind=kind, dur=dur)


def expr(who, e):
    return dict(k='expr', who=who, e=e)


def wait(dur):
    return dict(k='wait', dur=dur)


def game(n, view, first, hands, pool, label):
    return dict(k='game', n=n, view=view, first=first, hands=hands, pool=pool, label=label)


def turn(who, no):
    return dict(k='turn', who=who, no=no)


def draw(who, color, num):
    return dict(k='draw', who=who, c=color, n=num)


def guess(who, target, num, ok, slow=False):
    return dict(k='guess', who=who, target=target, num=num, ok=ok, slow=slow)


def place(who):
    return dict(k='place', who=who)


def win(who, text):
    return dict(k='win', who=who, text=text)


def rps(a, b):
    return dict(k='rps', a=a, b=b)


def coin(result):
    return dict(k='coin', result=result)


W, K = 'white', 'black'

SCRIPT = [
    # ───────────────────────────── 片头 ─────────────────────────────
    title('达芬奇密码', '姐妹对决 · 三局两胜', dur=3.6, style='main'),
    stage('stage'),

    # ───────────────────────────── 序幕：Clau 提议 ─────────────────────────────
    say(A, 'Claudette～在发呆吗？', e='smile'),
    say(B, '没有。在想事情。', e='neutral'),
    say(A, '那正好，陪姐姐玩一局达芬奇密码好不好？', e='happy', emote='note', hop=True),
    think(B, '……又是这种语气。真拿她没办法。', e='pout'),
    say(B, '规则？', e='think'),
    say(A, '很简单。黑白两色，零到十一，一共二十四张。每人先拿四张，从小到大排好。', e='smile'),
    say(A, '轮到你，就摸一张牌，然后猜对方一张暗牌的数字。'),
    say(B, '猜中就翻开，还能接着猜；猜错，就要把自己刚摸的牌亮出来。', e='neutral'),
    say(A, '诶，你知道嘛。', e='surprise', emote='exclaim'),
    say(B, '我只是问问，你记不记得。', e='smug'),
    say(A, '……先把对方的牌全翻开的人赢。三局两胜，怎么样？', e='smile', emote='sweat'),
    say(B, '玩就玩。', e='smug'),
    cap('前两局是「上帝视角」：观众能看到双方所有的牌，她们自己看不到。', 3.6),

    # ───────────────────────────── 第一局 ─────────────────────────────
    title('第一局', '上帝视角 · Clau 先手'),
    stage('board'),
    game(1, 'god', A,
         hands={A: [(W, 0), (K, 2), (W, 4), (K, 5)], B: [(K, 4), (K, 6), (K, 7), (K, 11)]},
         pool=(6, 10), label='第一局 · 上帝视角'),
    turn(A, 0),
    say(A, '你好呀 Claudette，很高兴和你同台。我先手，就承让啦。', e='smile'),
    say(B, 'Claudette，请多指教。我不爱说废话，翻牌见真章。', e='neutral'),
    wait(0.4),
    say(A, '……那是你自己的名字哦？', e='surprise', emote='question'),
    say(B, '……是口误。', e='flustered', emote='sweat'),
    think(B, '紧张了。……不，没有紧张。'),
    think(A, '四张全是黑牌……好显眼呢。', e='think'),
    cap('Claudette 起手四张全黑：4、6、7、11。Clau 是 0、2、4、5，全是小数。'),

    # 第 1 手 · Clau
    turn(A, 1),
    think(A, '第一张摸黑牌。每摸到一张黑牌，她的候选就少一个。', e='think'),
    draw(A, K, 10),
    think(A, '她的黑牌只能从九个数里出。最左边是零的可能最大，四成多。猜中也停手。'),
    say(A, '那就翻牌见真章吧。最左边那张，是零吗？', e='smile'),
    guess(A, 'B1', 0, ok=False),
    place(A),
    think(A, '差一点……黑十只好亮出来了。', e='troubled'),

    # 第 2 手 · Claudette
    turn(B, 2),
    draw(B, W, 2),
    think(B, '她亮出了黑十，那她最右边的暗黑牌最多是九。是九的可能，过半。', e='think'),
    say(B, '不是零。这一下算你白猜。我只出一刀。', e='smug'),
    guess(B, 'A4', 9, ok=False),
    place(B),
    think(B, '……白二亮了。', e='pout'),
    think(A, '白二排在她最左边……那她的黑牌，全都比二大。', e='think', emote='sparkle'),

    # 第 3 手 · Clau
    turn(A, 3),
    draw(A, K, 9),
    think(A, '只剩三、四、六、七、八、十一。最左边是三的可能有三分之二；中了，再赌最右边是十一。', e='determined'),
    say(A, '你那张白二把底露了一点哦，谢谢啦。这回我也看准了再出手。', e='smile'),
    guess(A, 'B1', 3, ok=False),
    place(A),
    think(A, '三分之二……也会落空呢。', e='troubled', emote='sweat'),

    # 第 4 手 · Claudette
    turn(B, 4),
    draw(B, W, 10),
    think(B, '白十……位置太危险了。要是亮出来，它右边那张就藏不住了。', e='think', emote='sweat'),
    think(B, '黑九也翻开了，她那张暗黑牌比九小。是八的可能，七成以上。只猜这一张。'),
    say(B, '你也送了我一张黑九，扯平。我还是老规矩，看准一张就出手。', e='neutral'),
    guess(B, 'A4', 8, ok=False),
    place(B),
    think(B, '……白十亮了。最右边那张，藏不住了。', e='pout'),
    cap('四手全部落空，0 : 0！但白10 一亮，它右边那张黑牌只可能是 11。'),

    # 第 5 手 · Clau
    turn(A, 5),
    draw(A, K, 0),
    think(A, '白十右边那张黑牌，只能是十一。剩下三张，在四、六、七、八里。', e='think'),
    wait(0.3),
    think(A, '等等。她刚才，猜我是八。', e='surprise', emote='exclaim'),
    think(A, '没有人会去猜自己手里的牌——所以黑八，不在她那里。', e='determined'),
    think(A, '是四、六、七。'),
    say(A, '我听到了你那句「看准再动」。这回，我一口气说完。', e='determined'),
    guess(A, 'B4', 11, ok=True),
    guess(A, 'B1', 4, ok=True),
    guess(A, 'B2', 6, ok=True),
    guess(A, 'B3', 7, ok=True, slow=True),
    place(A),
    win(A, '第一局 · Clau 胜'),
    think(B, '四张……全中？', e='surprise', emote='exclaim'),
    say(A, '因为你猜了我的八呀。报出来的数字，也会说话哦。', e='happy'),
    say(B, '我只算了猜中的概率……没算报数时漏出去的东西。', e='pout'),
    say(B, '这笔账，我记下了。', emote='anger'),
    say(A, '随时奉陪～', e='smile', emote='note'),

    # ───────────────────────────── 第二局 ─────────────────────────────
    title('第二局', '上帝视角 · 输家 Claudette 先手'),
    game(2, 'god', B,
         hands={A: [(W, 4), (K, 6), (K, 8), (K, 11)], B: [(K, 1), (K, 2), (W, 9), (K, 10)]},
         pool=(6, 10), label='第二局 · 上帝视角'),
    turn(B, 0),
    say(B, '第二局，我先手。上局的学费交过了，这局我少说话，多算账。', e='neutral'),
    say(A, '又见面啦。这局你先手，我洗耳恭听。', e='smile'),
    think(B, '黑一、黑二挨在一起，是我的软肋。报数之前，先想清楚它会泄露什么。', e='think'),
    cap('Claudette 是 1、2、9、10，Clau 是 4、6、8、11。'),

    # 第 1 手 · Claudette
    turn(B, 1),
    draw(B, K, 4),
    think(B, '她最右边那张黑牌，是十一的可能接近一半。猜中就停，黑四要藏好。', e='think'),
    say(B, '慢慢来可以，但我不喜欢空着手走。先试试最右边。', e='neutral'),
    guess(B, 'A4', 11, ok=True),
    place(B),
    think(A, '一上来就被点中了……', e='surprise', emote='sweat'),

    # 第 2 手 · Clau
    turn(A, 2),
    draw(A, K, 7),
    think(A, '她的白牌夹在第三、第四张中间，最右边那张黑牌比白牌还大……是十的可能，五成多。', e='think'),
    say(A, '一上来就点中我的十一，好眼力。我也试试你最右边那张。', e='smile'),
    guess(A, 'B4', 10, ok=True),
    place(A),

    # 第 3 手 · Claudette
    turn(B, 3),
    draw(B, W, 0),
    think(B, '白零在我手里，她的牌都比零大。那张黑牌……是九的可能过半。', e='think'),
    say(B, '你拿走我的十，我拿走你的十一。一换一，很公平。接着来。', e='neutral'),
    guess(B, 'A3', 9, ok=False),
    place(B),
    think(A, '她猜我是九……', e='think'),
    think(A, '那黑九，不在她手里。', e='determined', emote='sparkle'),
    cap('历史重演？Clau 又从报出的数字里读出一条线索：Claudette 没有黑9。'),

    # 第 4 手 · Clau
    turn(A, 4),
    draw(A, K, 0),
    think(A, '她没有黑九，那三张黑牌都在一到五里。最左边是一，再赌下一张是二。', e='determined'),
    say(A, '一换一确实公平。你那张白零一亮，左边就清楚多了。', e='smile'),
    guess(A, 'B1', 1, ok=True),
    guess(A, 'B2', 2, ok=True),
    place(A),
    think(B, '……又被读了。我明明说过，要先想清楚的。', e='pout', emote='sweat'),

    # 第 5 手 · Claudette（陷阱）
    turn(B, 5),
    draw(B, K, 9),
    think(B, '黑九……现在才来。', e='surprise'),
    think(B, '她以为我没有黑九。那就，让她一直这么以为。', e='smug'),
    cap('Claudette 摸到了黑9——Clau 那条推论，从这一刻起失效了。', 3.6),
    think(B, '她最左边那张，是零的可能有七成多。猜中就停，把黑九藏好。', e='think'),
    say(B, '左边两张给你了，我不慌。牌没翻完，就还没结束。', e='neutral'),
    guess(B, 'A6', 0, ok=True),
    place(B),

    # 第 6 手 · Clau（踩雷）
    turn(A, 6),
    draw(A, K, 3),
    think(A, '没公开的黑牌，只剩四、五、九。', e='think'),
    think(A, '那张是她后来摸的……可九只有一张，五的可能更大。'),
    think(A, '她已经能推出我全部的黑牌了。这一回合，必须冲。', e='determined'),
    say(A, '你说得对，牌没翻完就没结束。所以这一回合，我想试着把它翻完。'),
    guess(A, 'B5', 4, ok=True),
    guess(A, 'B7', 5, ok=False, slow=True),
    place(A),
    think(B, '……踩中了。', e='smug'),
    think(A, '不是五……那张，是九。', e='surprise', emote='exclaim'),
    think(B, '而且，她猜我是五——那黑五，不在她手里。', e='smug'),

    # 第 7 手 · Claudette（全押）
    turn(B, 7),
    draw(B, W, 2),
    think(B, '她的三张暗黑牌，只剩六、七、八。最后那张白牌在三、四、五里，三选一。', e='think'),
    think(B, '停手的话，下一回合她就赢了。……全押。'),
    say(B, '你猜我是五的时候，也等于告诉我，你手里没有五。这回轮到我一口气说完。', e='smug'),
    guess(B, 'A3', 8, ok=True),
    guess(B, 'A5', 7, ok=True),
    guess(B, 'A2', 6, ok=True),
    guess(B, 'A1', 4, ok=True, slow=True),
    place(B),
    win(B, '第二局 · Claudette 胜'),
    think(A, '把我上一局的招数，原样还回来了呢。', e='surprise'),
    say(A, '厉害！我输得心服口服。', e='happy', hop=True),
    say(B, '……一比一。', e='happy'),
    think(B, '痛快。'),

    # ───────────────────────────── 幕间：猜拳 ─────────────────────────────
    stage('stage'),
    title('决胜局之前', '先手怎么定？', dur=2.4),
    say(A, '一比一……那就来决胜局吧。先手怎么定呢？', e='think'),
    say(A, '猜拳吧！赢的人自己选先后手。', e='happy', emote='note', hop=True),
    say(B, '行。赢了我选先手。', e='neutral'),
    say(A, '我也选先手～', e='smile'),

    # 第 1 拳
    think(A, '猜拳没什么好算的。随手出个布吧。', e='smile'),
    think(B, '没有信息可用。随手出布。', e='neutral'),
    rps('paper', 'paper'),
    say(A, '心有灵犀呢。', e='happy'),
    say(B, '……再来。', e='pout'),

    # 第 2 拳
    think(A, '上一拳平了，那就换一个。石头。', e='think'),
    think(B, '又是平局。那就换一个，石头。', e='think'),
    rps('rock', 'rock'),
    say(A, '诶，又是平局？', e='surprise', emote='question'),
    emote(B, 'dots'),

    # 第 3 拳
    think(A, '她前两拳是布、石头。照这个习惯，下一拳多半是剪刀……那我出石头。', e='think'),
    think(B, '她前两拳和我一样。照这个习惯，她该出剪刀了。我坚持出石头。', e='think'),
    rps('rock', 'rock'),
    say(A, '我们想法也太像了吧！', e='surprise', emote='sweat'),

    # 第 4 拳
    think(A, '越算越容易撞车……出一拳谁都没出过的。剪刀！', e='determined'),
    think(B, '她说要跟自己不像一点……那就剪刀。', e='think'),
    rps('scissors', 'scissors'),
    wait(0.5),
    say(B, '……我们是在照镜子吗。', e='pout'),
    say(A, '大概是吧，毕竟是姐妹嘛。', e='happy'),
    think(B, '……谁跟你一样。', e='flustered'),

    # ───────────────────────────── 幕间：抛硬币（Claudette 提议） ─────────────────────────────
    say(B, '再这样下去天都黑了。抛硬币。', e='neutral'),
    say(B, '正面你先，反面我先。'),
    say(A, '好呀，交给硬币。', e='smile'),
    coin('heads'),
    say(B, '……连硬币都偏心。', e='pout', emote='anger'),
    say(A, '那姐姐就不客气啦。', e='happy', hop=True),

    # ───────────────────────────── 决胜局（隐藏视角） ─────────────────────────────
    title('决胜局', '这一次，牌面不再向你公开', dur=3.2, style='dark'),
    stage('board'),
    game(3, 'hidden', A,
         hands={A: [(K, 0), (K, 1), (W, 7), (W, 11)], B: [(W, 4), (W, 8), (K, 9), (W, 9)]},
         pool=(9, 7), label='决胜局 · 隐藏视角'),
    cap('隐藏视角：和她们一样，你只能看到翻开的牌。', 3.4),
    turn(A, 0),
    say(A, '四拳四平，看来只有牌能分出胜负了。请多指教。', e='smile'),
    say(B, '决胜局，打完了才算数。镜子也有照偏的时候。来吧。', e='neutral'),

    # 第 1 手 · Clau
    turn(A, 1),
    think(A, '她是白、白、黑、白。白牌占了大头，先摸白牌。', e='think'),
    draw(A, W, 2),
    think(A, '最左边那张白牌，是零的可能最大，四成左右。猜中也停手。'),
    say(A, '镜子照偏了也好，至少能分出胜负。最左边那张，是零吗？', e='smile'),
    guess(A, 'B1', 0, ok=False),
    place(A),
    think(A, '……白二要贴着我那两张黑牌亮出来了。', e='troubled', emote='sweat'),

    # 第 2 手 · Claudette
    turn(B, 2),
    draw(B, K, 2),
    think(B, '白二贴在她第二张黑牌右边，那两张黑牌都不超过二。', e='think'),
    think(B, '而黑二……刚好在我手里。', e='smug'),
    think(B, '那就只能是零和一。'),
    say(B, '你那张白二落的位置太关键了。我先拿走两张确定的。'),
    guess(B, 'A1', 0, ok=True),
    guess(B, 'A2', 1, ok=True),
    place(B),
    think(A, '被一口气拿走两张……', e='troubled'),

    # 第 3 手 · Clau
    turn(A, 3),
    draw(A, W, 5),
    think(A, '她说……「两张确定的」。', e='think'),
    think(A, '只有黑二在她手里，我那两张才算得上确定。', e='surprise', emote='exclaim'),
    think(A, '那她刚摸的那张黑牌，就是二。', e='determined'),
    think(A, '她最左边的白牌比二大……是三的可能，六成左右。拼一下。'),
    say(A, '你说那两张是「确定的」，这句我听进去了。镜子照偏，有时候是因为话多了一句。'),
    guess(A, 'B5', 2, ok=True),
    think(B, '……我多说了一句。', e='flustered', emote='sweat'),
    guess(A, 'B1', 3, ok=False),
    place(A),
    think(A, '差一点。', e='troubled'),

    # 第 4 手 · Claudette
    turn(B, 4),
    draw(B, W, 1),
    think(B, '她剩下两张白牌，在六、七、十、十一里。先猜六，中了就赌十一，直接结束。', e='think'),
    say(B, '你说得对，上一手我话多了。这回少说，多猜。', e='neutral'),
    guess(B, 'A3', 6, ok=False),
    place(B),
    think(B, '……有点可惜。', e='pout'),
    think(A, '她猜我是六……那白六，不在她手里。', e='think', emote='sparkle'),

    # 第 5 手 · Clau
    turn(A, 5),
    draw(A, W, 3),
    think(A, '白零只能在牌堆，白六不在她手里……她的白牌只剩五种可能。', e='think'),
    think(A, '我只剩两张暗牌了。这一手，必须拼到底。', e='determined'),
    say(A, '少说多猜，我也一样。不管结果怎样，跟你下棋很开心。', e='smile'),
    guess(A, 'B1', 4, ok=True),
    guess(A, 'B3', 10, ok=False, slow=True),
    place(A),
    think(A, '……不是十。', e='troubled'),

    # 第 6 手 · Claudette
    turn(B, 6),
    draw(B, W, 10),
    think(B, '……白十。', e='surprise', emote='exclaim'),
    think(B, '最后一块拼图。她的白牌，只剩七和十一。', e='smug'),
    say(B, '跟你下棋我也很开心。这一手，我把它说完。', e='happy'),
    guess(B, 'A3', 7, ok=True),
    guess(B, 'A4', 11, ok=True, slow=True),
    place(B),
    win(B, '决胜局 · Claudette 胜'),
    dict(k='reveal_all'),
    cap('亮牌：Claudette 最后摸到的那张，正是白10。'),

    # ───────────────────────────── 尾声 ─────────────────────────────
    stage('stage'),
    say(A, '恭喜你，Claudette。二比一，赢得漂亮。', e='happy'),
    say(B, '这次是牌站在我这边。你推理很准，连我一句多余的话都没放过。', e='neutral'),
    think(A, '猜错的代价，不只是翻开一张牌……还要看它会照亮旁边的哪些牌。', e='smile'),
    think(B, '这个游戏比的不是谁算得准，是谁漏得少。', e='think'),
    say(B, '……下次，也要陪我玩。', e='flustered'),
    wait(0.7),
    say(B, '……姐姐。', emote='heart', wav='assets/voice_override/B_jiejie.wav'),  # Melo 单念「姐姐」会糊，取自「我的姐姐」的后半段
    say(A, '诶？刚才，你叫我什么？', e='surprise', emote='exclaim'),
    say(B, '……什么也没叫。', e='flustered', emote='sweat'),
    say(A, '嗯！下次也陪你，随时奉陪。', e='happy', emote='note', hop=True),
    wait(0.8),
    title('完', '配音：华燕（Clau）· Melo（Claudette）\n表情差分：Nano Banana 2.1\n对局：两位 Opus 选手的真实三局（洗牌种子可复验）',
          dur=5.5, style='end'),
]
