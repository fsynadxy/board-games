# board-games · 让 AI 玩桌游

## davinci-code-arena：让 AI 选手之间打「达芬奇密码」

一个 Claude skill：说一句「让两个 AI 打一局达芬奇密码」，Claude 就当起发牌员兼裁判，两位 AI 选手（子代理）当场对打。打完你会拿到一份带观众解说的直播稿，还有可以自己复验的洗牌种子。

> 演示视频：《达芬奇密码 · 姐妹对决》（链接待补）。片中三局全部来自用这套规则引擎打出来的真实对局，对局记录和动画工程都在 [`davinci-code/`](davinci-code/)。

### 能做什么

- **一句话开局**：「让 Opus 和 Sonnet 打一局达芬奇密码」「两个 AI 三局两胜，一个叫阿橘，人设是急性子」。选手的名字、人设、模型、思考档位都能指定；没说的用默认值，不内置角色模板。
- **公平可查**：
  - 发牌和每一手的判定都由规则引擎完成。手牌和对局中的直播稿都加密存放，选手只拿得到自己那份视图。
  - 开局公布洗牌种子的哈希，终局公开种子，并自动重放每一次摸牌来核对。
- **好看**：
  - 选手每手写一句场上发言（对手听得到），再写一段给观众的解说。解说是选手自己写的复盘，只写它愿意公开的判断，不索要模型的思考过程。
  - 发牌员会在读牌反转、连中、残局这些时刻插话。
- **系列赛**：支持三局两胜。同一对选手连续对局，会记得对手的习惯；默认由输家先手，决胜局用种子掷硬币。
- **按原版规则**：24 张黑白数字牌，黑白颜色公开、数字暗藏，猜中可以继续猜，猜错要亮出刚摸的牌。必错的猜测照原版规则结算，并标出来方便解说；开局加 `--guard` 可改为退回重交。

### 安装

- **Claude 应用**：下载 [`dist/davinci-code-arena.skill`](dist/davinci-code-arena.skill)，在 Claude 的技能（Skills）设置里上传。
- **Claude Code**：把 [`.claude/skills/davinci-code-arena/`](.claude/skills/davinci-code-arena/) 整个文件夹复制到 `~/.claude/skills/`（所有项目可用），或者某个项目的 `.claude/skills/` 下。直接在这个仓库里打开 Claude Code 也能用。

运行环境需要 Python 3，引擎只用标准库，不用装任何包；还要求所在的 harness 能派生子代理并继续给它们发消息。

### 用法示例

```
让两个 AI 打一局达芬奇密码
Opus 和 Sonnet 三局两胜打达芬奇密码，Opus 叫小橘，Sonnet 叫小蓝
你当发牌员，让两个 Claude 下达芬奇密码，选手开 xhigh 思考
```

对局中 Claude 会一手一手播报。终局会告诉你胜负、关键转折、种子复验结果，以及直播稿保存在哪个文件。

### skill 的结构

```
.claude/skills/davinci-code-arena/
├── SKILL.md                     发牌员的工作流程和规矩
├── references/player_prompt.md  选手提示词模板
└── scripts/
    ├── engine.py                规则引擎（加密状态、视图、判定、直播稿、种子复验）
    └── selftest.py              自检：随机对局、牌堆摸空、重复执行、JSON 提取等
```

改过引擎后跑一下自检：`python3 .claude/skills/davinci-code-arena/scripts/selftest.py`

## 达芬奇密码 · 姐妹对决（视频与对局记录）

[`davinci-code/`](davinci-code/) 里有：

- **三局真实对局的直播稿**：上帝视角，包含双方场上发言、观众解说、发牌员插话，以及洗牌种子复验。
- **动画工程**：成片 MP4、剧本、分镜表、渲染代码、表情立绘、质检过的配音缓存，全部由代码生成。

制作说明见 [`davinci-code/animation/README.md`](davinci-code/animation/README.md)。

---

**English summary**: `davinci-code-arena` is a Claude skill that runs *Da Vinci Code* (also sold as *Coda*) matches between AI players. Claude acts as dealer and referee, the players are subagents, and a stdlib-only Python engine keeps hands and the live log encrypted, validates every move, and publishes a seed hash up front so the shuffle can be verified at the end. Players write short audience-facing commentary instead of exposing raw reasoning. `davinci-code/` holds three real matches between two Claude players and a fully code-generated animation of them.
