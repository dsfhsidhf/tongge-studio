# 使用说明 · 童声工坊作曲引擎

> 这是**开发者向**的 POC 说明。它不是面向老师的成品 App——老师「输入场景一键出歌」的 Web 端尚未实现（见 OPTIMIZATIONS O2）。

## 1. 环境

- Python 3.9+（开发时使用 3.12 实测；本仓库已修掉一处只有 3.12 才懂的 f-string 嵌套引号，3.9 可编译通过）
- `numpy`（`python3 -m pip install -r requirements.txt`）
- 可选：
  - Chrome / Chromium：生成 PDF；路径可通过环境变量 `CHROME_BIN` 指定。
  - macOS 自带 `afconvert`：把 WAV 转为 m4a；没有它则只产出 WAV。
- 没有其他 Python 依赖，没有联网、没有数据库。

## 2. 三条最短路径

```sh
# 验证一首歌的年龄适配规则
python3 engine/song_engine.py validate songs/xishou_xiaoban.json

# 构建歌曲包（无 Chrome 时加 --no-pdf；要打 zip 加 --zip）
python3 engine/song_engine.py build songs/shouwanju_xiaoban.json \
  --teaching "engine/机器可读/教学卡/shouwanju_xiaoban.json" \
  --out build/shouwanju_xiaoban --no-pdf

# 交付级验收（需要完整 PDF / WAV / m4a）
python3 engine/verify_pack.py build/shouwanju_xiaoban
```

已实测：用 3.12 + numpy 构建收玩具歌大约 1.5s（`--no-pdf`），`validate` 的结论为 `PASS`。

## 3. song_engine.py 子命令

| 命令 | 作用 | 示例 |
|---|---|---|
| `validate <song.json>` | 年龄适配检查：一屏输出 PASS / WARN / FAIL 与待人工项；FAIL 时退出码非 0 | `... validate songs/xishou_xiaoban.json` |
| `build <song.json> --out DIR [--teaching FILE] [--no-pdf] [--zip] [--cheer]` | 生成全部成品：4 版 WAV（清唱 / 伴奏 / 慢速 / 完整）、m4a、MIDI、简谱 md+html、歌词卡 html、教唱卡 html、PDF、校验报告、歌曲包说明 | 见上 |
| `build-all --song-dir songs --teaching-dir engine/机器可读/教学卡 --out-dir build [--no-pdf] [--zip]` | 批量构建全部歌；输出 `汇总报告.md` 与每首 zip | 见下 |
| `render <song.json> --out DIR [--versions clean,inst,slow,full]` | 只渲染 WAV | |
| `midi <song.json> --out DIR` | 只生成 MIDI | |
| `jianpu <song.json> --out DIR` | 只生成 `简谱.md` / `简谱.html` | |
| `cards <song.json> --teaching T.json --out DIR` | 只生成 `歌词卡.html` / `教唱卡.html` | |
| `pdf <in.html> <out.pdf>` | 用 Chrome headless 打印一个 PDF | |

> `--cheer` 是 A/B 的「欢快档」编曲（`xishou_xiaoban` 有欢快版变体）。`--zip` 会产生完整版 + 轻量版（去掉 WAV）。

### 3.1 全量构建

```sh
python3 engine/song_engine.py build-all \
  --song-dir songs \
  --teaching-dir "engine/机器可读/教学卡" \
  --out-dir build --no-pdf --zip
```

> 全量 WAV 体积很大（7 首约 336MB，见 README），仓库不带 `build/`；建议按需构建一首。

### 3.2 define 你自己的歌

1. 复制 `songs/xishou_xiaoban.json` 为 `songs/<id>.json`；
   - `meta.id`：小写拼音 + `_xiaoban` / `_zhongban` / `_daban`（后缀要与 `ageBand` 对应，否则校验报警）；
   - 改 `meta`（标题、场景、年龄班、时长、曲风）、`music`（旋律 / 和弦 / 段落 / 拍号 / 速度）、`lyricLines`、`notes`。
2. 写两份内容源（现有 7 首已有现成文件可参考）：
   - `engine/机器可读/歌词/<id>.json`
   - `engine/机器可读/教学卡/<id>.json`（build 时用 `--teaching` 传入）
   - 可选：`engine/机器可读/演奏要点/<id>.json`（供简谱页脚 `teachingTips` 的 fail-fast 比对）
3. 调整 `engine/age_rules.json` / `engine/styles.json` — **不要直接手改数字**；它们应是从规则表/曲风库原样提取的机器可读版本，变更要留记录。
4. 跑 `validate`，把 FAIL 修成 PASS；WARN 必须登记到 `expected_warns.json`（并写明理由），否则 `verify_pack` 会报「新出现的 WARN」。
5. `build` → `verify_pack` → 人工审核项逐项签字。
6. 把生成物的预览 / 验收记录归档；不要把真实儿童信息写进任何文件。

## 4. 校验输出怎么读

`validate` 输出示例（洗手歌）：

```
[PASS] R-01 音域：实际 C4–A4（60–69）｜规则 C4–A4（60–69）
...
[人工] R-21 押韵比例 ≥50%：机器不判韵，教研组人工核
[人工] 抽象词/生词数量（≤0/0）：教研组人工核
[人工] 动作语义安全（歌词正文）：教研组人工核
[人工] 切分/附点比例：机器未细分，教研组人工核
结论：PASS
```

- `PASS` = 机器校验通过；
- `WARN` = 需要说明的预期情况（如「欢快档故意换伴奏型」），必须登记；
- `FAIL` = 不得出包；
- `[人工]` = **机器不判，必须人看**。它不参与 PASS 计算，也不能在对外口径里当作通过。

## 5. 输出文件（build）

| 文件 | 说明 |
|---|---|
| `清唱版.wav` / `.m4a` | 主旋律器乐版（不是真人或 AI 演唱） |
| `伴奏版.wav` / `.m4a` | 纯伴奏 |
| `慢速跟练版.wav` / `.m4a` | 0.8× 速度 + 节拍器 |
| `完整版.wav` / `.m4a` | 主旋律 + 伴奏 |
| `<歌曲名>.mid` | MIDI，可二次编辑 |
| `简谱.md` / `简谱.html` / `简谱.pdf` | A4 简谱；`teachingTips` 在页脚 |
| `歌词卡.html` / `.pdf` | 每句配动作提示，自动缩放到 1 页 |
| `教唱卡.html` / `.pdf` | 教学目标、步骤、动作和时长、安全提示 |
| `校验报告.json` | 每项 check 的 status / detail / values |
| `歌曲包说明.md` | 曲目信息、文件清单、版权声明、校验明细、待人工项 |
| `歌曲包_<id>.zip` / `..._轻量版.zip` | `--zip` 时生成；轻量版不含 WAV |

## 6. verify_pack.py 交付级验收

```sh
python3 engine/verify_pack.py build/shouwanju_xiaoban
python3 engine/verify_pack.py build      # traversal of subdirectories
```

它检查：必需文件齐全、每个 PDF 1 页、WAV 44.1kHz/单声道/16bit、峰值与静音、慢速版时长比 1.25、校验报告无 FAIL、报告的 WARN 已在 `expected_warns.json` 注册、简谱音符与 JSON 逐小节一致、歌词字数 = 带字音符数、说明文件含版权关键词。

> 无 Chrome 用 `--no-pdf` 时，请把 `verify_pack` 当作**最终验收**；缺 PDF 会按预期报缺失。

## 7. 常见问题

| 问题 | 处理 |
|---|---|
| `SyntaxError: f-string: ...` / `No module named numpy` | 先 `python3 -m pip install -r requirements.txt`；建议 Python 3.12。若仍使用 3.9，至少需要 numpy。 |
| `未找到 Chrome，跳过 PDF` | 设置 `CHROME_BIN=/path/to/chrome`；或 `--no-pdf` 先出无 PDF 草稿。 |
| 没有 m4a | 非 macOS 没有 `afconvert`；WAV 可用，属已知限制（O8）。 |
| 自动校验 PASS 但担心押韵/动作安全 | `[人工]` 项一直存在；`validate` 的 PASS 不代表内容审核通过。 |
| 不知道一首歌从哪里改 | 从 `songs/xishou_xiaoban.json` + `engine/机器可读/歌词/xishou_xiaoban.json` + `教学卡/xishou_xiaoban.json` 三份一起看。 |
| 想给老师直接用 | 目前发压缩包 / 打印 PDF；一键网页还没做（O2）。 |

格式字段的完整说明：[SONG_FORMAT.md](SONG_FORMAT.md)；年龄规则：[AGE_RULES.md](AGE_RULES.md)；改进入口：[OPTIMIZATIONS.md](OPTIMIZATIONS.md)。
