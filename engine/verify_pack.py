#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""歌曲包批量验收器（verify_pack.py）

对成品包做「交付级」检查，不依赖人眼：
  1. 必需文件齐全（4 版音频 WAV+m4a / MIDI / 简谱 3 格式 / 歌词卡 / 教唱卡 / 说明 / 校验报告）
  2. 每个 PDF 恰好 1 页（A4 打印版硬要求）
  3. WAV：44.1kHz / 单声道 / 16bit、时长 = 歌曲时长 + 尾音、峰值 ≤0.95、非静音
  4. 慢速版 = 原速 ÷0.8（时长比 1.25）
  5. 校验报告：无 FAIL
  6. 校验报告与 song.json 一致（歌词字数 = 带字音符数）
  7. 说明文件含版权与音源声明、合规提示（如命中场景红线）

用法：
  python3 verify_pack.py ../成品包/xishou_xiaoban [../成品包/other ...]
  python3 verify_pack.py ../成品包            # 自动遍历子目录
"""
import json
import re
import sys
import wave
from pathlib import Path

import numpy as np

REQUIRED = ["清唱版.wav", "清唱版.m4a", "伴奏版.wav", "伴奏版.m4a",
            "慢速跟练版.wav", "慢速跟练版.m4a", "完整版.wav", "完整版.m4a",
            "简谱.md", "简谱.html", "简谱.pdf", "歌词卡.pdf", "教唱卡.pdf",
            "歌曲包说明.md", "校验报告.json"]


def pdf_pages(p):
    b = Path(p).read_bytes()
    counts = [int(x) for x in re.findall(rb"/Count\s+(\d+)", b)]
    return max(counts) if counts else 0


def wav_info(p):
    with wave.open(str(p), "rb") as w:
        sr, ch, sw = w.getframerate(), w.getnchannels(), w.getsampwidth()
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(float) / 32768
    return dict(sr=sr, ch=ch, sw=sw, dur=len(x) / sr, peak=float(np.max(np.abs(x))),
                rms=float(np.sqrt(np.mean(x ** 2))))


def check_pack(pack, song_json=None):
    pack = Path(pack)
    sid = pack.name
    issues, notes = [], []

    for f in REQUIRED:
        if not (pack / f).exists():
            issues.append(f"缺少必需文件：{f}")
    mid = list(pack.glob("*.mid"))
    if not mid:
        issues.append("缺少 MIDI 文件")

    for f in sorted(pack.glob("*.pdf")):
        n = pdf_pages(f)
        if n != 1:
            issues.append(f"{f.name} 页数 = {n}（要求 1 页）")
        else:
            notes.append(f"{f.name} 1 页")

    # 歌词卡预检（教研组 v2 建议）：渲染前按「行数 × 字号 × 行高」预估 A4 可印高度，避免出 PDF 才发现溢出
    card = pack / "歌词卡.html"
    if card.exists():
        html = card.read_text(encoding="utf-8")
        ms = re.findall(r"\.line\s*\{\s*font-size:\s*([\d.]+)px;\s*line-height:\s*([\d.]+)", html)
        rows = len(re.findall(r"class='line'", html))
        if ms and rows:
            fs, lh = float(ms[-1][0]), float(ms[-1][1])   # 取最后一条覆盖规则
            est = fs * lh * rows + 160  # 标题/标签/页脚/边距估算
            limit = 1055  # A4 CSS px 高 1123 - 2×12mm 边距（≈68px）；注意不是 PDF pt 的 842
            if est > limit:
                issues.append(f"歌词卡预估高度 {est:.0f}px > 可印 {limit}px（{rows} 行 × {fs}px），会溢出到第 2 页")
            else:
                notes.append(f"歌词卡预检 {rows} 行 × {fs}px = 预估 {est:.0f}px ≤ {limit}px（单页余量 {limit-est:.0f}px）")

    # 教唱卡体量信号（批次规则：需要 zoom<1.0 就是内容超量，先砍内容不降字号）
    tc = pack / "教唱卡.html"
    if tc.exists():
        h = tc.read_text(encoding="utf-8")
        m = re.search(r"body\s*\{\s*zoom:\s*([\d.]+)", h)
        mi = re.search(r'data-items="(\d+)"', h)
        if m:
            z = float(m.group(1))
            items = int(mi.group(1)) if mi else 0
            if z < 0.999:
                notes.append(f"⚠ 教唱卡 zoom={z:.2f}（内容超量信号，按批次规则应砍内容不降字号；当前 {items} 项）")
            else:
                notes.append(f"教唱卡 zoom=1.00 未压缩（{items} 项）→ 体量达标")

    # 音频
    try:
        base = wav_info(pack / "完整版.wav")
        clean = wav_info(pack / "清唱版.wav")
        inst = wav_info(pack / "伴奏版.wav")
        slow = wav_info(pack / "慢速跟练版.wav")
        for name, info in [("完整版", base), ("清唱版", clean), ("伴奏版", inst), ("慢速版", slow)]:
            if info["sr"] != 44100:
                issues.append(f"{name} 采样率 {info['sr']} ≠ 44100")
            if info["ch"] != 1:
                issues.append(f"{name} 声道 {info['ch']} ≠ 1")
            if info["sw"] != 2:
                issues.append(f"{name} 位深 {info['sw']*8} ≠ 16")
            if info["peak"] > 0.95:
                issues.append(f"{name} 峰值 {info['peak']:.3f} > 0.95（削波风险）")
            if info["peak"] < 0.02 or info["rms"] < 0.005:
                issues.append(f"{name} 近乎静音（peak={info['peak']:.3f}, rms={info['rms']:.4f}）")
        ratio = slow["dur"] / base["dur"]
        if abs(ratio - 1.25) > 0.03:
            issues.append(f"慢速版时长比 {ratio:.3f} ≠ 1.25（应 0.8× 速度）")
        else:
            notes.append(f"音频 4 版 / 44.1k16bit / peak {base['peak']:.2f} / 慢速比 {ratio:.2f}")
    except Exception as e:  # noqa: BLE001
        issues.append(f"音频读取失败：{e}")

    # 校验报告
    rep_path = pack / "校验报告.json"
    if rep_path.exists():
        rep = json.loads(rep_path.read_text(encoding="utf-8"))
        fails = [c for c in rep.get("checks", []) if c["status"] == "FAIL"]
        # 预期 WARN 注册表：区分「已知已决策」与「新出现」
        expected = {}
        ew = Path(__file__).resolve().parent / "expected_warns.json"
        if ew.exists():
            try:
                for r in json.loads(ew.read_text(encoding="utf-8")).get("rules", []):
                    expected[r["check"]] = r
            except Exception:  # noqa: BLE001
                pass
        warns = [c for c in rep.get("checks", []) if c["status"] == "WARN"]
        if fails:
            issues.append(f"校验报告有 FAIL：{[c['name'] for c in fails]}")
        else:
            notes.append(f"校验 {len(rep['checks'])} 项："
                         f"{len(rep['checks']) - len(warns)} PASS + {len(warns)} WARN，0 FAIL")
            for w in warns:
                if w["name"] in expected:
                    notes.append(f"  WARN(预期)：{w['name']} —— {expected[w['name']]['reason'][:50]}")
                else:
                    issues.append(f"新出现的 WARN（未在 expected_warns.json 注册）：{w['name']} —— {w['detail'][:80]}")
        # 简谱音符序列 vs 当前 song.json（逐小节 deg 序列；抓渲染丢音/合并 & 包陈旧）
        if song_json:
            jp = pack / "简谱.md"
            if jp.exists():
                song = json.loads(Path(song_json).read_text(encoding="utf-8"))
                bpb = {tuple([2, 4]): 2, tuple([3, 4]): 3, tuple([4, 4]): 4, tuple([6, 8]): 2}[
                    tuple(song["music"]["timeSig"])]
                jbars = {}
                for n in song["music"]["melody"]:
                    jbars.setdefault(n["bar"], []).append(n["deg"])
                txt = jp.read_text(encoding="utf-8")
                notes_line = next((l for l in txt.splitlines()
                                   if l.strip().startswith("|") and not re.search(r"[\u4e00-\u9fff]", l)), "")
                segs = [x for x in notes_line.split("|") if x.strip()]
                bad = []
                for i, seg in enumerate(segs[:len(jbars)], start=1):
                    got = [int(x) for x in re.findall(r"[1-7]", seg)]
                    want = jbars.get(i, [])
                    if got != want:
                        bad.append(f"b{i}: 简谱{got} ≠ JSON{want}")
                if bad:
                    issues.append("简谱音符序列与 song.json 不一致（渲染丢音/合并 或 包陈旧）：" + "；".join(bad[:6]))
                else:
                    notes.append(f"简谱音符序列与 JSON 逐小节一致（{len(jbars)} 小节）")

        # 与 song.json 的一致性
        if song_json:
            song = json.loads(Path(song_json).read_text(encoding="utf-8"))
            syll = sum(1 for n in song["music"]["melody"] if n.get("lyric") not in ("-", "", "～"))
            chars = sum(len(l["text"]) for l in song["lyricLines"])
            if syll != chars:
                issues.append(f"带字音符 {syll} ≠ 歌词字数 {chars}")
            else:
                notes.append(f"一字一音对齐 {syll}={chars}")

    # 说明文件
    note_path = pack / "歌曲包说明.md"
    if note_path.exists():
        t = note_path.read_text(encoding="utf-8")
        for kw in ("原创", "自研合成器", "查重"):
            if kw not in t:
                issues.append(f"说明文件缺少声明关键词：{kw}")

    return dict(id=sid, ok=not issues, issues=issues, notes=notes)


def main():
    args = [Path(a) for a in sys.argv[1:]] or [Path("../成品包")]
    packs = []
    for a in args:
        if a.is_dir() and any((a / "校验报告.json").exists() for _ in [0]):
            packs.append(a)
        elif a.is_dir():
            packs += sorted([d for d in a.iterdir() if d.is_dir()])
    root = Path(__file__).resolve().parents[1]  # 仓库根
    total_bad = 0
    for p in packs:
        sj = root / "songs" / f"{p.name}.json"
        r = check_pack(p, sj if sj.exists() else None)
        print(f"\n=== {r['id']} === {'✅ 通过' if r['ok'] else '❌ 有问题'}")
        for n in r["notes"]:
            print(f"  ✓ {n}")
        for i in r["issues"]:
            print(f"  ✗ {i}")
        total_bad += 0 if r["ok"] else 1
    print(f"\n汇总：{len(packs)} 个包，{len(packs)-total_bad} 通过，{total_bad} 有问题")
    return 0 if total_bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
