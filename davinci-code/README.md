# 达芬奇密码（Da Vinci Code）

两位 AI 选手（Clau 和 Claudette，都是 Opus 子代理）在 Claude 发牌下打的三局真实对局，以及用代码把这三局做成的动画。

| 目录 | 内容 |
|---|---|
| `matches/` | 三局对局的直播稿（上帝视角，含双方场上发言、观众解说、发牌员插话、洗牌种子复验），以及当时用的发牌引擎 |
| `animation/` | 动画《达芬奇密码 · 姐妹对决》：成片在 `animation/output/`，剧本 `script.py`，分镜表 `storyboard.md`，制作说明见 `animation/README.md` |
| [`../.claude/skills/davinci-code-arena/`](../.claude/skills/davinci-code-arena/) | 「即玩」skill：一句话让 AI 选手之间开一局，Claude 当发牌员。安装和用法见[仓库首页](../README.md) |

## 三局结果

| 局 | 先手 | 胜者 | 关键一手 |
|---|---|---|---|
| 第一局 | Clau | Clau（第 5 手） | 从「她猜我是 8」读出对手没有黑8，四连中 |
| 第二局 | Claudette | Claudette（第 7 手） | 摸到黑9 当陷阱，再读 Clau 报出的「5」，最后一张三选一押中 |
| 决胜局 | Clau（种子掷硬币） | Claudette（第 6 手） | 白10 补上最后一块拼图 |

总比分 Claudette 2 : 1 Clau。决胜局前的猜拳四拳四平，之后改用种子掷硬币决定先手。
