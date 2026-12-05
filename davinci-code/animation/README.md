# 达芬奇密码 · 姐妹对决（代码动画）

三局真实对局（Clau vs Claudette，两位 Opus 选手）改编的动画，全部由代码生成。

- 成片：`output/达芬奇密码_姐妹对决.mp4`（1280×720，30fps，约 11 分钟）
- 剧本：`script.py`（每条 cue 就是一个镜头动作）
- 分镜表：`storyboard.md`（时间码由配音长度自动排出）

## 制作流程

| 步骤 | 文件 | 说明 |
|---|---|---|
| 配音 | `build_voice.py`、`tools/tts.py` | sherpa-onnx 1.13.8；Clau = 华燕（piper zh_CN-huayan），Claudette = Melo（MeloTTS 中英）。声库地址来自 claude 仓库安卓桌宠的 `VoicePacks.kt` |
| 配音质检 | `qa_voice.py` | 用转写模型听每一句，按拼音比对，念歪的重新合成 |
| 表情差分 | `tools/nb.py`、`tools/gen_expr.py` | opencode 的 Nano Banana 2.1（`gemini-nano-banana-2.1`），在绿幕上只改脸 |
| 立绘 | `tools/make_sprites.py` | 身体用原图（Claudette 白底用泛洪抠图），脸用 NB 的表情差分，对齐后羽化贴上 |
| 时间轴 | `engine/timeline.py` | 剧本 → 轨道（位置、翻牌、表情、气泡……都是时间的函数） |
| 画面 | `engine/render.py` | Pillow 逐帧绘制，四进程并行，ffmpeg 编码 |
| 声音 | `engine/audio.py` | 音效、BGM 全部代码合成；每句台词统一响度，成片标准化到 -16 LUFS |

## 重新生成

声库（约 260MB）和字体（约 25MB）没有放进仓库，先下载：

```bash
bash tools/fetch_assets.sh    # 下载华燕、Melo 声库和霞鹜文楷字体
pip install sherpa-onnx==1.13.8 pypinyin
python3 tools/make_sprites.py # 只有改了表情图才需要：重新合成立绘
python3 build_voice.py        # 合成配音（build/voice 里已经有质检过的缓存，会直接跳过）
python3 make.py               # 全片
python3 make.py --preview 85  # 只看某一秒的画面
python3 make.py --audio-only  # 只重做音轨
```

注：Melo 单独念「姐姐」会糊，所以最后那句取自「我的姐姐」的后半段（`assets/voice_override/B_jiejie.wav`），
并在 Melo 词典里补了「姐姐」「妹妹」的读音。
