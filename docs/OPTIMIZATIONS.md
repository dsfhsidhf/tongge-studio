# 优化项 · 童声工坊 POC → 可交付 v1.0

> 审查对象：`engine/song_engine.py`、`engine/verify_pack.py`、`songs/*.json` 与随仓库文档。
> 优先级：**P0** = 真给幼儿园老师用 / 对外发布前必须做；**P1** = 2 周内值得做；**P2** = 产品化。
> 每条写清「现状 / 证据 → 改法 → 验收」，不写空泛的“持续优化”。

## 一览

| # | 优先级 | 优化项 | 一句话 |
|---|---|---|---|
| O1 | P0 | Python 3.12 依赖语法 / 环境说明 | 原代码在系统 Python 3.9 直接 SyntaxError；已在开源副本修好这一处 |
| O2 | P0 | 跨平台工具链 | `afconvert` 仅 macOS，Chrome 路径写死（现可 `CHROME_BIN` 覆盖） |
| O3 | P0 | 教师端工作流 / 用户验证 | 目前是 CLI + JSON；20 场景未完成；5 名老师试用未做 |
| O4 | P0 | 版权 / 授权链 | 查重是人工级；没有每首歌的来源、哈希、权利登记 |
| O5 | P0 | 人工审核闭环 | 「待人工」的四项不进入 PASS，但也没有正式审核工作流 |
| O6 | P0 | 自动化测试 + CI | 没有 pytest / CI；只有页面内的 validate + verify |
| O7 | P0 | JSON Schema 与错误兜底 | 缺字段时可能直接 traceback；没有 schema 文件 / 版本迁移 |
| O8 | P1 | 构建可复现 / 内容指纹 | 没有记录引擎版本 / 输入 hash / 构建日期，旧产物易混 |
| O9 | P1 | 音频质量 / 真实演唱 | 音源是自研电子合成；没有真正的“演唱”；需老师听测 |
| O10 | P1 | 交付体积与分发 | 7 首 4 版 WAV 约 336MB；无按需构建 / 云端分发策略 |
| O11 | P1 | 规则与人工项的可追溯 | 24 条规则 vs 自动 18–19 项；需要逐项审核记录和责任人 |
| O12 | P1 | 无障碍 / 打印 | 卡片字号自动压缩，最小字号、对比度、阅读顺序未验证 |
| O13 | P2 | 多语言 & 教师培训 | 只有中文；没有教师使用手册 / 培训视频 |
| O14 | P2 | DSH / 工具化 | 目前只是 prompt preset，没有 validate/build 可调用工具 |
| O15 | P2 | 评测与效果指标 | 没有课堂试用数据 / 教师复用率 / 修改率等指标 |

---

## P0 · 真给老师用之前

### O1 环境依赖与 Python 版本兼容（已修一次）

**现状 / 证据**

- 原 `song_engine.py` 的「编曲档位」行在 f-string 里嵌套了相同引号的 f-string（需要 **Python 3.12+**）。本机系统 Python 3.9 实测直接：
  `SyntaxError: f-string: unmatched '['`。
- 没有 `requirements.txt`；只有 `import numpy`；没有写清 Python 版本要求。
- 本仓库已把该行改成 `format(...)` 字符串拼接的 3.9 兼容写法，并加了 `requirements.txt`；`python3 compile(...)` 在 3.9 通过、3.12 上 `validate` PASS。
- 仍未在 Python 3.9 + numpy 的完整环境跑过 3.12 的全部构建（本机 3.9 无 numpy）。

**改法**

1. 在 README 明确 Python 版本（建议 3.12）与 `pip install -r requirements.txt`；
2. 把 `compile()` 测试、validate 测试加入 CI，双版本矩阵（3.9 / 3.12）；
3. 干跑 `python3 -m py_compile` 的守卫或 `python_requires`。

**验收**：CI 在 3.9、3.12 上都通过 compile；3.12 完整 build 通过；README 明确环境。

### O2 跨平台工具链

**现状 / 证据**

- `engine/song_engine.py:38`：Chrome 路径默认 `/Applications/Google Chrome.app/...`，现已支持 `CHROME_BIN` 覆盖；没有其他自动探测。
- `:822`：`afconvert` 是 **macOS only**（没有时 `wav_to_m4a` 打印 warn 并继续，但没有 m4a → verify_pack 会报缺文件）。
- PDF 依赖 Chrome headless；没有 Chrome 就用 `--no-pdf`，但 verify_pack 会报缺失。
- Windows / Linux 从未测试。

**改法**

- 自动探测 Chrome（mac / linux / windows 常见路径）；没找到时明确告诉用户设置 `CHROME_BIN`；
- m4a 走 FFmpeg 或 `libmp3lame` 等跨平台替代；找不到则明确「只支持 WAV」，并给 verify 的降级参数；
- 写 CI 的 Linux 跑法，并在 README 标注「macOS 完整，Linux 部分」；
- 给 Windows 提供 PowerShell 示例。

**验收**：Linux CI 能 `validate + build --no-pdf --no-m4a`（或等价 flag）通过；错误信息能让用户一步定位。

### O3 教师端工作流 / 真实教师验证

**现状 / 证据**

- 当前创建一首歌：手改 JSON → CLI validate → build → verify。普通幼儿园老师无法操作。
- 原项目进度：**20 场景其余 11 首未开始；5 名老师试用未开始；Web / 小程序打包未开始**。
- 目标「老师输入场景 → 一键拿到适龄曲风 + 填词 + 简谱 + 伴奏 + 教唱卡」仍是方案，不是能用的产品。

**改法**

1. 做一个**老师可用的表单页**（场景、年龄班、时长、情绪）→ 推荐曲风 / 模板 → 生成 / 预览 / 下载；先不接 LLM，用白名单模板 + 规则；
2. 给 5 位老师做任务型试用（找歌→改词→打印→上课），量「愿意继续用 / 首版平均耗时 / 放弃点」；
3. 不追求 20 首先铺量：先把 5 个高频场景做到「能直接用」；
4. 做「一键打包文件夹给老师」：简谱 + 歌词卡 + 教唱卡 + 音频（轻量包）。

**验收**：5 名老师中 ≥4 名独立完成一次从输入到打印；平均耗时 ≤10 分钟；至少 3 名愿意下次继续用；有原话记录与问题清单。

### O4 版权 / 授权链的登记

**现状 / 证据**

- 原声明：旋律原创、音源自研（numpy 合成）、不接第三方采样；但歌词查重是「人工比对级」，没有权威库。
- 没有每首歌的 **权利登记表**（作者、日期、来源、歌词/旋律/音频的授权、哈希、版本）。
- LICENSE-CONTENT 明确「教学可用，不得商业发行转售」；这与 MIT 代码是两种许可，容易混淆。

**改法**

1. 新增 `RIGHTS.json`（或 `rights/`）：每首歌一行 / 一条 JSON，含 `id, title, authors, created, source, lyricsOriginal, melodyOriginal, audioSynthesis, hash`；
2. 接入权威查重 / 版权检索（人工服务也可），保存检索凭证与日期；
3. 在 README 与每个 `歌曲包说明.md` 里用同一版权模板；
4. 代码 MIT / 内容专用许可两种 license 并列，CI 检查不存在未登记的新歌。

**验收**：任一首歌都能追溯「谁写的、什么时候、依据什么、哪些部分原创、哈希是多少」；查重报告可复现。

### O5 人工审核项的闭环

**现状 / 证据**

- 自动校验 ~18–19 项；仍有 4 项 `[人工]`：
  - R-21 押韵比例 ≥50%
  - 抽象词 / 生词数量
  - 动作语义安全（歌词正文）
  - 切分 / 附点比例（大班 ≤25%）
- 这些没有签字、没有审核记录、没有「谁看过」，只要机器 PASS 就能出包。
- 原交接文档也承认押韵、抽象词等「仍为人工核」。

**改法**

- 做一个「人工审核 sheet」：每首歌的 4 项 + 审核人 + 日期 + 结论 + 疑问；
- 不签完不允许发布（build 增加 `--require-review <review.json>`）；
- 把「待人工」从展示文字变成状态字段（pending / passed / waived by …）；
- 把审核规则接到 `compliance.json` 与场景红线。

**验收**：任何 release 包都有一份可查的人工审核记录；没有签字的歌 build 返回非零退出码。

### O6 自动化测试 + CI

**现状 / 证据**

- 仓库没有 `tests/`、没有 pytest 配置、没有 `.github/workflows`；原项目只有「页面内 validate + verify」。
- 本次开源验证只跑过：3.12 `validate` 7 首 PASS、`build --no-pdf` 1 首通过（耗时 1.5s）；没有回归夹具。
- `song_engine.py` 很大（约 1500 行，80k 字符）且全在一个文件，测试难以单独跑。

**改法**

1. 把纯函数拆出：`compute_duration` / `validate_rules` / `parse_song` / `jianpu_text`；
2. pytest：合法样例 → PASS、越界样例 → FAIL、各年龄班边界、公告 / 闰日等（如有）；
3. golden 文件：同一 JSON 的 `简谱.md` 输出固定快照；
4. CI：Python 3.12 跑 `validate all` + `build` 一首（`--no-pdf`）+ `verify_pack`（预设 fixture）；
5. 加 pre-commit：`python -m compileall engine`。

**验收**：PR 上 CI 通过；新增规则时同时有正/反例测试；删掉核心规则可以让 CI 红。

### O7 JSON Schema 与错误兜底

**现状 / 证据**

- `song.json` 的字段有很多必填项（`meta/music/melody/lyricLines/...`），但仓库没有 `.schema.json`；
- 校验函数 `parse_song()` / `validate()` 遇到缺字段可能直接 `KeyError` / `IndexError` traceback；
- 版本号只有 `schema: tongge.song/v1` 和 `meta.version`，没有迁移器。

**改法**

- 写 `schema/tongge.song.v1.schema.json`；build 前先 validate；
- 把 `KeyError` 转成友好的「缺少字段 X（示例见 docs/SONG_FORMAT.md）」；
- 加 schemaVersion 规则：不认识的版本 → 拒绝并提示；
- 提供 `xiaoban` / `zhongban` / `daban` 的边界 fixture。

**验收**：删掉 `music.melody` 等字段时有中文错误说明，不吐 traceback；schema 验证在 CI 中运行。

---

## P1

### O8 构建可复现 / 内容指纹

- **现状**：没有记录 `engine` 版本、构建时间、输入文件 hash；`build` 不会清空旧 out 目录，改过歌再 build 会残留旧文件（例如删掉的段落 PDF）。
- **改法**：每次 build 写 `build-info.json`：`{engineVersion, songSha256, sourceHashes, builtAt, pythonVersion, cheer, noPdf}`；build 前后对比 / 清理旧文件；在 zip 里带上。
- **验收**：同一 input 再 build，hash 一致（除 createdAt 外所有产物字节一致）；旧产物残留=0。

### O9 音频质量与真实听感

- **现状**：自研合成器音色偏「电子玩具琴 / 音乐盒」；「清唱版」其实是主旋律器乐版，不是真人 / AI 演唱；原项目承认未做 5 名老师真实听测。
- **改法**：做 5 位老师的盲听（每首 30 秒）；记录「愿不愿意在课堂放」「孩子反应」「音量 / 音色抱怨」；
  若接入更自然音源 → 必须先核版权（自带 CC0 / 授权采样）；
  把「清唱版」在 UI / 文案改成「主旋律器乐版」以免误解。
- **验收**：听测记录；至少 4/5 老师认可「能在课堂用」；若录音 / AI 音源有授权文件。

### O10 交付体积与分发

- **现状**：WAV × 4/首约 10–20MB；7 首 336MB；仓库只保留 JSON + 1 个 3.4MB 轻量样例。
- **改法**：默认只出轻量包（m4a / PDF / MIDI），WAV 作为「高质量选项」；实现 `--light`；
  Releases 分「源代码」「样例包」「全量音频（可选）」，或对象存储；
  在 `歌曲包说明` 标注音频大小 / 下载来源。
- **验收**：轻量包 < 5MB/首；教师可在一个 ZIP 里拿到全部可打印材料；无需懂 Python。

### O11 规则与人工项的可追溯

- **现状**：`age_rules.json` 是「机器可读版」，但原规则表（v1.5）可能更新；`validate` 不会记录用了哪个版本；
  `expected_warns.json` 的允许理由必须手工登记，新增 WARN 会被 verify 抓到（好），但谁来批准没有记录。
- **改法**：在 `song.json` 的 report 里写 `rulesVersion`、`stylesVersion`；每次规则变更走 PR + 审批人；
  报告里带版本与 snapshot；`expected_warns` 加 `approvedBy`、日期。
- **验收**：任意 report 都可指向确切规则版本；两个版本结果不同有 diff。

### O12 无障碍 / 打印细节

- **现状**：歌卡有自动缩放（缩到 1 页，最小可能压到 0.70），没有验证最小字号 / 对比度 / 阅读顺序；
  简谱中「一」与延音线「—」同形（原项目已把它记为 v2 优化项）；
  只做了 A4 打印样式，没做无障碍审计。
- **改法**：给字号设下限（例如 ≥9pt）；老师大字版 / 简化版；用不同颜色或括号区分歌词「一」与延长线；
  走查 WCAG / 打印黑白效果与色盲友好；键盘 / 屏幕阅读器（若做 Web 端）。
- **验收**：1 页时最小字号 ≥9pt；打印前预览无截断；「一 / —」可辨。

---

## P2 · 产品化

### O13 多语言 / 教师培训

- 中文 only；做英文歌词 / 拼音标注；老师培训手册、3 分钟演示视频、常见问题。

### O14 DSH / 工具化

- 现在只声明了 Agent preset「童声工坊 · 儿歌作曲官」（prompt 引导），没有把 validate / build 暴露为工具；
- 可封装 `tongge_validate(song)`、`tongge_build(song, teaching)` 等 DSH tools；每次调用返回 PASS/FAIL/待人工；
- **注意**：不要将儿童个人信息送进模型上下文；生成歌词走人工审核；工具要强制「FAIL 不许出包」。

### O15 评测与效果指标

- **现状**：没有「5 名老师试用」数据 / 教师复用率 / 修改率 / 课堂使用次数。
- **改法**：做最小指标集（首次完成时间、是否愿意继续用、修改比例、打印率），每次试用记录，公开报告。

---

## 已在本仓库完成的修改

1. **脱敏**：去掉内部昵称（改「作曲组 / 教研组 / 维护者」）、内部路径，改写相对路径（`engine/`、`songs/`、`docs/`）并修正校验器查找路径。
2. **Python 3.9 语法修复**：拆掉 nested f-string（原第 1311 行）；`compile()` 在 3.9 通过、3.12 运行 `validate` 通过。
3. **`CHROME_BIN` 环境变量**：不再只能使用 macOS 默认路径。
4. 新增 `requirements.txt`、`docs/OPTIMIZATIONS.md`、`docs/USAGE.md`、`docs/COMPLIANCE.md`、`LICENSE-CONTENT.md`。
5. 添加可选 DSH bundle：`dsh/cordis.patch.yml`（preset `tongge`）。

> 其余上表项仍待做——欢迎 issue / PR。
