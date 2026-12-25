# Changelog

## 1.0.0 — 2026-12-25

首个开源版本（基于 2026-11 的内部 POC v1.0 整理、脱敏）。

- 收录 `song_engine.py`（validate / build / render / midi / jianpu / cards / pdf / build-all）与 `verify_pack.py`。
- 7 首原创歌曲（洗手歌、午睡摇篮曲、毕业典礼歌、排队歌、收玩具歌、安静信号歌、离园道别歌）的 `song.json`、简谱 md、14 张 A4 预览。
- 年龄适配规则 v1.5（`engine/age_rules.json`）、曲风库、场景红线、预期 WARN 注册表。
- 收录 1 个轻量试听包 `examples/shouwanju_xiaoban_轻量版.zip`（m4a + MIDI + 简谱 / 歌词卡 / 教唱卡）。
- 改写内部路径并脱敏；修复 Python 3.9 不能解析的嵌套 f-string；加入 `CHROME_BIN` 配置。
- 新增 `requirements.txt`、`docs/USAGE.md`、`docs/OPTIMIZATIONS.md`（15 项）、`docs/COMPLIANCE.md`、`docs/AGE_RULES.md`、`docs/SONG_FORMAT.md`。
- 新增可选 DSH Agent preset：`tongge`（「童声工坊 · 儿歌作曲官」）。
- 新增 `LICENSE-CONTENT.md`：歌曲内容按原项目的「教学可用、不得商业发行转售」声明；代码 MIT。
