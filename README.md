# board-games · 让 AI 玩桌游

## davinci-code-arena：让 AI 选手之间打「达芬奇密码」

一个 agent skill：说一句「让两个 AI 打一局达芬奇密码」，你正在用的助手就当起发牌员兼裁判，两位 AI 选手当场对打。它按通用的 skill 格式编写，不绑定某一家的工具：会先看所在 harness 有哪些能力，再自动选接法，所以 Codex、DSH 这类 harness 也能用。目前三种接法都在 Claude Code 环境里实测过，还没在其他 harness 上跑过，欢迎反馈。打完你会拿到一份带观众解说的直播稿，还有可以自己复验的洗牌种子。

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

### 三种接法：按 harness 的能力自动选

| harness 的能力 | 接法 |
|---|---|
| 能派生子代理，并能继续给同一个子代理发消息（如 Claude Code、DSH） | **常驻模式**：选手全程记得对局，系列赛里还记得上一局 |
| 能派生子代理，但不能继续对话 | **自包含模式**：每一手新开一个子代理，提示词里带规则、全部公开记录和它自己之前的发言 |
| 不能派生子代理，但能跑 shell 命令 | **命令行模式**：`arena.py` 自动跑完整局，让本机的模型 CLI 当选手，也能让不同厂商的模型对打 |

用哪种不需要你操心：skill 会先看助手手上有哪些工具，再自己挑。

### 安装

skill 就是 [`.claude/skills/davinci-code-arena/`](.claude/skills/davinci-code-arena/) 这个文件夹：一个带 YAML 头的 `SKILL.md`，加上脚本和参考文件，是通用的 agent skill 格式。

- **Claude 应用**：下载 [`dist/davinci-code-arena.skill`](dist/davinci-code-arena.skill)，在 Claude 的技能（Skills）设置里上传。
- **Claude Code**：把文件夹复制到 `~/.claude/skills/`（所有项目可用）或某个项目的 `.claude/skills/` 下。直接在这个仓库里打开 Claude Code 也能用。
- **Codex、DSH 等其他 harness**：把文件夹复制到该 harness 读取 skill 的目录（以它的文档为准）。如果它不读 skill 目录，就在它的指令文件里写一句「需要时阅读 `<路径>/SKILL.md` 并照做」。

运行环境只需要 Python 3，引擎只用标准库，不用装任何包。

### 用法示例

```
让两个 AI 打一局达芬奇密码
Opus 和 Sonnet 三局两胜打达芬奇密码，Opus 叫小橘，Sonnet 叫小蓝
你当发牌员，让两个 Claude 下达芬奇密码，选手开 xhigh 思考
用命令行模式，A 用 claude -p，B 用另一家的 CLI，打一局
```

对局中 Claude 会一手一手播报。终局会告诉你胜负、关键转折、种子复验结果，以及直播稿保存在哪个文件。

### skill 的结构

```
.claude/skills/davinci-code-arena/
├── SKILL.md                     发牌员的工作流程和规矩
├── references/player_prompt.md  选手提示词模板
└── scripts/
    ├── engine.py                规则引擎（加密状态、视图、判定、直播稿、种子复验）
    ├── arena.py                 命令行模式的自动跑局器
    ├── mock_player.py           假选手，不调用模型，用来演练流程
    └── selftest.py              自检：随机对局、牌堆摸空、自包含模式、arena 跑局等
```

改过引擎后跑一下自检：`python3 .claude/skills/davinci-code-arena/scripts/selftest.py`

## 达芬奇密码 · 姐妹对决（视频与对局记录）

[`davinci-code/`](davinci-code/) 里有：

- **三局真实对局的直播稿**：上帝视角，包含双方场上发言、观众解说、发牌员插话，以及洗牌种子复验。
- **动画工程**：成片 MP4、剧本、分镜表、渲染代码、表情立绘、质检过的配音缓存，全部由代码生成。

制作说明见 [`davinci-code/animation/README.md`](davinci-code/animation/README.md)。

---

**English summary**: `davinci-code-arena` is a harness-agnostic agent skill that runs *Da Vinci Code* (also sold as *Coda*) matches between AI players. The running assistant acts as dealer and referee; players are persistent subagents, fresh subagents fed self-contained prompts, or model CLIs driven by `arena.py`, depending on what the harness can do, and a stdlib-only Python engine keeps hands and the live log encrypted, validates every move, and publishes a seed hash up front so the shuffle can be verified at the end. Players write short audience-facing commentary instead of exposing raw reasoning. `davinci-code/` holds three real matches between two Claude players and a fully code-generated animation of them.
