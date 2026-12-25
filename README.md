# 童声工坊 · tongge-studio

> **幼儿园作曲助手（开源 POC）**：老师给出场景（洗手 / 午睡 / 收玩具 / 排队 / 离园 / 毕业典礼…），得到一份适龄、可打印、可直接教的儿歌成品：**简谱 + 歌词卡 + 教唱卡 + MIDI + WAV / m4a + 校验报告**。

![童声工坊歌曲包三件套](screenshots/00-cover.png)

*真实页面预览：`洗手歌` 简谱（带演奏要点）、`洗手歌` 歌词卡、`收玩具歌` 教唱卡。歌曲为规则引擎原创，演示内容均为虚构。*

---

## 30 秒了解

- **一句话**：不是「AI 生成音乐」，而是 **纯规则引擎**：一份 `song.json` 同时供「人看的简谱 / 机器校验 / 音频渲染」三处消费，保证同源可复现。
- **7 首原创儿歌 + 1 个 A/B 变体**：洗手歌、午睡摇篮曲、毕业典礼歌、排队歌、收玩具歌、安静信号歌、离园道别歌。
- **可验证**：音域、跳进、歌词字数、小节数、结构、调号、拍号、速度、高音持续等 18–19 项自动校验；**未通过不出包**；人工项单独列出，绝不混进 PASS。
- **零依赖**：无 CDN、无外部字体、无第三方采样；合成器由 numpy 自己写。
- **可复现**：所有音频、MIDI、简谱、卡片都由 JSON 生成；同一份输入 → 同一份输出。
- **额外**：同一仓库附一个可选的 DSH Agent preset（「童声工坊 · 儿歌作曲官」）。

> ⚠️ 这是开源 POC，不是成熟 SaaS。**不承诺零版权风险或 100% 准确**；具体边界见 [docs/COMPLIANCE.md](docs/COMPLIANCE.md)。

## 快速开始

环境：Python 3.9+（在 3.12 实测）+ `numpy`。PDF 需要 Chrome / Chromium；m4a 转码使用 macOS 自带 `afconvert`（其他系统可只生成 WAV）。

```sh
git clone https://github.com/dsfhsidhf/tongge-studio.git
cd tongge-studio
python3 -m pip install -r requirements.txt

# 1）校验一首歌的年龄适配规则
python3 engine/song_engine.py validate songs/xishou_xiaoban.json

# 2）构建一首歌的歌曲包（--no-pdf 用于还没配 Chrome 的机器）
python3 engine/song_engine.py build songs/shouwanju_xiaoban.json \
  --teaching "engine/机器可读/教学卡/shouwanju_xiaoban.json" \
  --out build/shouwanju_xiaoban --no-pdf

# 3）有 Chrome 的机器：去掉 --no-pdf，再跑交付级验收
python3 engine/verify_pack.py build/shouwanju_xiaoban
```

> 环境变量 `CHROME_BIN` 可指定 Chrome / Chromium 路径（默认 macOS Chrome 路径）。
> 完整命令与字段说明：[docs/USAGE.md](docs/USAGE.md) · 数据格式：[docs/SONG_FORMAT.md](docs/SONG_FORMAT.md)

**只看成品？** 下载 [examples/shouwanju_xiaoban_轻量版.zip](examples/shouwanju_xiaoban_轻量版.zip)（约 3.4MB：m4a + MIDI + 简谱 / 歌词卡 / 教唱卡 PDF / 校验报告），或看 Releases 里的完整包。

## 7 首原创歌曲

| 歌曲 | 年龄班 | 场景 | 曲风 | 调 · 拍 · BPM | 时长 | 校验 |
|---|---|---|---|---|---|---|
| 洗手歌 `xishou_xiaoban` | 小班 | 洗手 · 过渡 | 律动操 | 1=C · 2/4 · ♩=96 | 30.0s | ✅ 18 PASS |
| 午睡摇篮曲 `wushui_zhongban` | 中班 | 午睡 | 摇篮曲 | 1=C · 3/4 · ♩=66 | 65.5s | ✅ 18 PASS |
| 毕业典礼歌 `biye_daban` | 大班 | 毕业典礼 | 合唱 / 仪式 | 1=C · 4/4 · ♩=92 | 83.5s | ✅ 18 PASS |
| 排队歌 `paidui_xiaoban` | 小班 | 排队 · 过渡 | 进行曲 | 1=C · 2/4 · ♩=104 | 27.7s | ✅ 18 PASS + 1 WARN |
| 收玩具歌 `shouwanju_xiaoban` | 小班 | 收玩具 · 过渡 | 律动操 | 1=C · 2/4 · ♩=96 | 30.0s | ✅ 18 PASS + 1 WARN |
| 安静信号歌 `anjing_xiaoban` | 小班 | 安静信号 | 游戏歌 | 1=C · 2/4 · ♩=88 | 32.7s | ✅ 18 PASS + 1 WARN |
| 离园道别歌 `liyuan_xiaoban` | 小班 | 离园道别 | 民谣 | 1=C · 4/4 · ♩=96 | 40.0s | ✅ 18 PASS |

> WARN 为已在 `expected_warns.json` 登记的预期项（如欢快档有意换型）。「洗手歌·欢快版」为 A/B 编曲变体，另见 `engine/song_engine.py build --cheer`。
> 备注：上述 WARN 的数字来自原始 POC 的验收记录；仓库只收录了 JSON 源与样例预览，完整 7 首成品音频未全部上传（见下）。

## 截图与成品长什么样

**简谱（带演奏要点）** — 老师可以打印这一页直接带唱：

![洗手歌简谱](screenshots/xishou_xiaoban_简谱_带演奏要点.png)

**歌词卡** — 每句配动作提示；A4 一页，可打印：

![洗手歌歌词卡](screenshots/xishou_xiaoban_歌词卡.png)

**教唱卡** — 教学目标、步骤、动作和时长、安全提示：

![收玩具歌教唱卡](screenshots/shouwanju_教唱卡.png)

更多预览（`screenshots/` 目录）：`paidui_xiaoban_歌词卡.png`、`paidui_xiaoban_教唱卡.png`、`biye_daban_简谱.png`、`anjing_xiaoban_简谱.png`、`liyuan_xiaoban_简谱.png`、`wushui_zhongban_简谱.png`、`paidui_xiaoban_简谱.png`。

## 仓库结构

```
engine/
  song_engine.py          JSON → 校验 / MIDI / WAV×4 / m4a / 简谱 / 歌词卡 / 教唱卡 / PDF / zip
  verify_pack.py          交付级验收（页数 / WAV 格式 / 静音 / 慢速比 / 简谱与 JSON 逐小节一致 / 预期 WARN）
  age_rules.json          年龄适配规则（v1.5，机器可读）
  styles.json             曲风库（速度区间 / 拍号 / 伴奏型）
  compliance.json         场景红线提示
  expected_warns.json     预期 WARN 注册表
  机器可读/{歌词,教学卡,演奏要点}/<id>.json   内容唯一源
songs/<id>.json           7 首歌的单一数据源
songs/简谱/<id>_简谱.md     由 engine 生成的简谱文本
screenshots/             交付预览（A4 页面截图）
examples/                1 个轻量试听包（收玩具歌）
docs/
  USAGE.md                详细使用说明
  SONG_FORMAT.md          song.json 字段规范（v1.4）
  AGE_RULES.md            年龄适配规则表（v1.5）
  OPTIMIZATIONS.md        优化项（P0 / P1 / P2，附代码证据）
  COMPLIANCE.md           版权、边界、数据与隐私
dsh/cordis.patch.yml     可选 DSH Agent preset 声明
```

## 如何做一首新歌（当前开发者向）

1. 复制 `songs/xishou_xiaoban.json` 作为模板，改 `meta.id`（小写拼音 + 年龄班后缀，如 `xxx_xiaoban`）与内容。
2. 写歌词与教学卡（`engine/机器可读/歌词/<id>.json`、`.../教学卡/<id>.json`），并把歌词同步进 `song.json` 的 `melody[].lyric` / `lyricLines`。
3. `python3 engine/song_engine.py validate songs/<id>.json` — 全 PASS 才继续。
4. `build` 如上；`verify_pack` 验收。
5. 人工审核项（押韵、抽象词、动作语义、切分/附点）必须有人签字；「待人工」不能当作通过。

> 原 POC 还没做「老师输入场景的一键 Web 页面」和 5 名老师试用（在优化项里）。目前是开发者 + 规则引擎工作流。
> 想用 DSH Agent 形式：安装后选择 Agent preset「童声工坊 · 儿歌作曲官」→ 它会按同一份规则与边界帮你生成 / 校验 JSON。
> 安装：`dsh plugin --profile desktop add github:dsfhsidhf/tongge-studio`

## 优化项

完整清单见 **[docs/OPTIMIZATIONS.md](docs/OPTIMIZATIONS.md)**（15 项，含代码证据与验收）。先看最关键的：

- **O1 环境依赖与可移植性**：原 engine 的 f-string 需要 Python 3.12+（系统 Python 3.9 直接 SyntaxError）——本仓库已改成 3.9 也能编译的写法；`CHROME_BIN` 可配置；但 `afconvert` 仍是 macOS-only。
- **O2 老师端产品化**：当前是 CLI + JSON 工作流，没有「场景 → 一键成品」的 Web / DSH 工具；20 场景还差 11 首，5 名老师试用未做。
- **O3 版权/授权登记**：歌词查重是「人工比对级」，无权威查重；需要逐首保存原创声明、来源、哈希与授权链。
- **O4 自动化测试 / CI**：没有 pytest / CI；当前只靠 page-level validate + verify_pack。
- **O5 内容安全与审核**：押韵、抽象词、动作语义、切分比例等仍人工判；需要评审工作流，不能让"待人工"漏进 PASS。
- **O6 音频质量**：目前没有真人/AI 演唱，「清唱版」是主旋律器乐版；音色是「电子玩具琴」，真实教师接受度未验证。
- **O7 数据模型 & 复现**：示例日期相对「今天」、没有内容哈希清单 / 版本迁移说明；多轮构建会残留旧文件。
- **O8 跨平台**：`afconvert` 只 macOS，PDF 依赖 Chrome；Windows / Linux 可用性未验证。
- **O9 国际化 / 无障碍**：只有中文；打印字号 / 对比度 / 键盘未走查。
- **O10 交付体积**：7 首 WAV×4 约 336MB；仓库只保留 JSON + 1 个轻量样例，完整成品应从 release / 对象存储按需下载。

## 版权与许可

- **代码 / 文档 / 工具**：MIT，见 [LICENSE](LICENSE)。
- **歌曲成品（`songs/`、`screenshots/`、`examples/` 中的歌词、简谱、音频、卡片）**：依原项目声明 —— **可自由用于幼儿园教学与园所活动；不得用于商业发行转售**，详见 [LICENSE-CONTENT.md](LICENSE-CONTENT.md)。
- **不是法律意见**；不承诺「零版权风险」；商用 / 公开发行前请做版权检索与法务确认。

## 数据与隐私

- 工作台/引擎不联网（无 HTTP、无 telemetry）。整个项目在这台机器本地运行。
- 生成只需输入场景文字 / JSON，不收集儿童姓名、照片或任何个人信息。
- 示例歌曲、歌曲名、歌词均为原创演示；不包含真实儿童或家长信息。
- 上传开源仓库前已扫描：无本机路径、内部昵称、账号、令牌或内部会话。

## License

Code: MIT. Content: see [LICENSE-CONTENT.md](LICENSE-CONTENT.md). See also [README.en.md](README.en.md).
