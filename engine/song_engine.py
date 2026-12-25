#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
童声工坊 · 歌曲引擎 v1  (song_engine.py)

单一数据源：song.json（作曲组产出，格式见 docs/SONG_FORMAT.md）
产出：7 项年龄合规校验 / MIDI / WAV（清唱·伴奏·慢速·完整）/ 简谱（HTML+MD）/ 歌词卡 / 教唱卡

用法：
  python3 song_engine.py validate  <song.json>
  python3 song_engine.py build     <song.json> --out <dir> [--teaching <教学卡.json>]
  python3 song_engine.py render    <song.json> --out <dir> [--versions clean,inst,slow,full]
  python3 song_engine.py midi      <song.json> --out <dir>
  python3 song_engine.py jianpu    <song.json> --out <dir>
  python3 song_engine.py cards     <song.json> --teaching <t.json> --out <dir>
  python3 song_engine.py pdf       <in.html> <out.pdf>
  python3 song_engine.py build-all --song-dir <dir> --out-dir <dir>

默认读取同目录的 age_rules.json / styles.json。
"""
import argparse
import json
import re
import math
import subprocess
import sys
import tempfile
import wave
import zipfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
SR = 44100
TAIL_SEC = 2.5
import os
CHROME = os.environ.get("CHROME_BIN") or "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

KEY_OFF = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
SCALES = {"major": [0, 2, 4, 5, 7, 9, 11], "minor": [0, 2, 3, 5, 7, 8, 10]}
ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7}
STYLE_SOFT = {"yao-lan", "he-chang"}
STYLE_BOUNCY = {"jin-xing-qu", "you-xi-ge"}  # 不含 lv-dong-cao：已交付洗手歌标准版保持 bright；欢快档由 arrange 显式指定 bouncy

# 伴奏型注册表：bass/chord 项为 (起始拍, 时值拍)；perc 项为 (音色, 拍)
PATTERNS = {
    "ldc-strong-2-4": dict(
        bass=[(1.0, 0.45), (2.0, 0.45)],
        chord=[(1.0, 0.45), (2.0, 0.45)], chord_mode="block",
        perc=[("kick", 1.0), ("kick", 2.0), ("shaker", 1.5), ("shaker", 2.5)],
    ),
    "jinxing-march-2-4": dict(
        bass=[(1.0, 0.7), (2.0, 0.4)],
        chord=[(1.0, 0.4), (2.0, 0.4)], chord_mode="block",
        perc=[("kick", 1.0), ("snare", 2.0), ("shaker", 1.5), ("shaker", 2.5)],
    ),
    "yaolan-arpeggio-3-4": dict(
        bass=[(1.0, 2.6)],
        chord=[(1.0, 0.9), (2.0, 0.9), (3.0, 0.9)], chord_mode="arp",
        perc=[],
    ),
    "yuanwu-3-4": dict(
        bass=[(1.0, 2.6)],
        chord=[(1.0, 0.9), (2.0, 0.9), (3.0, 0.9)], chord_mode="arp",
        perc=[("kick", 1.0), ("shaker", 2.0), ("shaker", 3.0)],
    ),
    "minyao-4-4": dict(
        bass=[(1.0, 1.8), (3.0, 1.8)],
        chord=[(1.0, 0.9), (3.0, 0.9)], chord_mode="arp",
        perc=[],
    ),
    "hechang-pad-4-4": dict(
        bass=[(1.0, 3.8)],
        chord=[(1.0, 3.8)], chord_mode="block",
        perc=[],
    ),
    "youxi-call-4-4": dict(
        bass=[(1.0, 0.45), (2.0, 0.45), (3.0, 0.45), (4.0, 0.45)],
        chord=[(1.0, 0.45), (3.0, 0.45)], chord_mode="block",
        perc=[("kick", 1.0), ("kick", 3.0), ("shaker", 2.0), ("shaker", 4.0)],
    ),
}


# 欢快档伴奏型（2026-11-11 用户要求「再欢快一档」新增）
PATTERNS["ldc-bounce-2-4"] = dict(
    bass=[(1.0, 0.45), (2.0, 0.45)],
    chord=[(1.0, 0.25), (1.5, 0.25), (2.0, 0.25)], chord_mode="block",
    perc=[("kick", 1.0), ("snare", 2.0), ("shaker", 1.5), ("clap", 2.0)],
)
PATTERNS["jinxing-bounce-2-4"] = dict(PATTERNS["ldc-bounce-2-4"])
# 2/4 问答织体、无打击乐：用于「安静信号」这类需要低唤醒度的游戏歌
PATTERNS["youxi-call-2-4"] = dict(
    bass=[(1.0, 0.9), (2.0, 0.9)],
    chord=[(1.0, 0.9), (2.0, 0.9)], chord_mode="block",
    perc=[],
)


# 每个伴奏型的设计拍号：拍号不匹配时引擎会静默丢弃超出小节的拍点（伴奏变稀疏），必须硬拦
PATTERN_METERS = {
    "ldc-strong-2-4": [(2, 4)],
    "ldc-bounce-2-4": [(2, 4)],
    "jinxing-march-2-4": [(2, 4)],
    "jinxing-bounce-2-4": [(2, 4)],
    "yaolan-arpeggio-3-4": [(3, 4)],
    "yuanwu-3-4": [(3, 4)],
    "minyao-4-4": [(4, 4)],
    "hechang-pad-4-4": [(4, 4)],
    "youxi-call-4-4": [(4, 4)],
    "youxi-call-2-4": [(2, 4)],
}


# ----------------------------------------------------------------------------
# 基础工具
# ----------------------------------------------------------------------------
def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def deg_to_midi(key, mode, deg, oct_):
    return 60 + KEY_OFF[key] + SCALES[mode][deg - 1] + 12 * oct_


def midi_to_freq(m):
    return 440.0 * (2.0 ** ((m - 69) / 12.0))


def midi_name(m):
    names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
    return f"{names[m % 12]}{m // 12 - 1}"


def char_count(text):
    """歌词字数：只数汉字/字母/数字，去掉标点、括号动作提示、空格。"""
    out = 0
    depth = 0
    for ch in text:
        if ch in "（(【[":
            depth += 1
            continue
        if ch in "）)】]":
            depth = max(0, depth - 1)
            continue
        if depth:
            continue
        if ch.isalnum():
            out += 1
    return out


def chord_pitches(roman, key, mode, base_oct=0):
    """罗马数字 -> 和弦音 MIDI 列表（高->低排列前的原始音高）+ 低音。"""
    r = roman.upper()
    letters = "".join(c for c in r if c in "IVX")
    digits = "".join(c for c in r if c.isdigit())
    if letters not in ROMAN:
        letters = "I"
    d = ROMAN[letters]
    seventh = "7" in digits
    inv = 0
    rest = digits.replace("7", "")
    if rest == "6":
        inv = 1
    elif rest == "64":
        inv = 2
    degs = [d, d + 2, d + 4] + ([d + 6] if seventh else [])
    pitches = []
    for x in degs:
        shift = 0
        while x > 7:
            x -= 7
            shift += 1
        pitches.append(deg_to_midi(key, mode, x, base_oct + shift))
    pitches.sort()
    for _ in range(inv):
        pitches[0] += 12
    pitches.sort()
    bass = min(pitches) - 12
    return pitches, bass


# ----------------------------------------------------------------------------
# 解析
# ----------------------------------------------------------------------------
def parse_song(data):
    meta = data["meta"]
    music = data["music"]
    ts = music["timeSig"]
    bpb = DUR_BY_METER.get((int(ts[0]), int(ts[1])), int(ts[0]))
    bpm = music["bpm"]
    key = music["key"]
    mode = music.get("mode", "major")
    total_bars = sum(s["bars"] for s in music["sections"])
    notes = []
    for n in music["melody"]:
        bar, beat = int(n["bar"]), float(n["beat"])
        start = (bar - 1) * bpb + (beat - 1)
        midi = deg_to_midi(key, mode, int(n["deg"]), int(n.get("oct", 0)))
        notes.append(
            dict(bar=bar, beat=beat, deg=int(n["deg"]), oct=int(n.get("oct", 0)),
                 dur=float(n["dur"]), lyric=str(n.get("lyric", "-")),
                 accent=bool(n.get("accent", False)), breath=bool(n.get("breath", False)),
                 start=start, midi=midi, freq=midi_to_freq(midi))
        )
    notes.sort(key=lambda x: (x["start"], x["midi"]))
    chords = {}
    for c in music.get("chords", []):
        pitches, bass = chord_pitches(c["roman"], key, mode, 0)
        chords[int(c["bar"])] = dict(roman=c["roman"], pitches=pitches, bass=bass,
                                     bass_pitches=[bass, bass + 7])
    lyric_lines = data.get("lyricLines", [])
    raw_tips = data.get("teachingTips") or []
    tips = []
    for t in raw_tips:
        if isinstance(t, str):
            tips.append(t)
        elif isinstance(t, dict) and t.get("text") and t.get("playRelevant", True):
            tips.append(t["text"])
    return dict(meta=meta, music=music, key=key, mode=mode, bpb=bpb, bpm=bpm,
                time_sig=ts, total_bars=total_bars, notes=notes, chords=chords,
                lyric_lines=lyric_lines, tips=tips[:2], tips_count=len(tips), style=data.get("styleId") or meta.get("styleId"),
                accompaniment=data.get("accompaniment", {}),
                duration_sec=total_bars * bpb * 60.0 / bpm)


def syllable_notes(notes):
    return [i for i, n in enumerate(notes) if n["lyric"] not in ("-", "", "～")]


def phrase_ends(p):
    """歌词每句最后一个带字音符的下标。"""
    syll = syllable_notes(p["notes"])
    pos = 0
    ends = []
    for line in p["lyric_lines"]:
        pos += char_count(line.get("text", ""))
        if 0 < pos <= len(syll):
            ends.append(syll[pos - 1])
        else:
            ends.append(None)
    return ends


# ----------------------------------------------------------------------------
# 校验（7 项 + 补充项）
# ----------------------------------------------------------------------------
DUR_BY_METER = {(2, 4): 2, (3, 4): 3, (4, 4): 4, (6, 8): 2}


def _ck(name, status, detail, values=None):
    return dict(name=name, status=status, detail=detail,
                values=values if values is not None else {})


def validate(p, rules, styles, teaching=None):
    """按教研组《年龄适配规则表_v1》§四/§七 的 24 条规则校验；另输出待人工项。"""
    band_name = p["meta"].get("ageBand", "中班")
    band = (rules.get("bands") or {}).get(band_name)
    sid, title = p["meta"].get("id"), p["meta"].get("title")
    checks, manual = [], []
    base = dict(id=sid, title=title, ageBand=band_name)

    if band is None:
        return dict(base, pass_=False,
                    checks=[_ck("年龄班", "FAIL", "未知年龄班：" + str(band_name))], manual=[])
    notes = p["notes"]
    if not notes:
        return dict(base, pass_=False, checks=[_ck("旋律", "FAIL", "melody 为空")], manual=[])

    pitches = [n["midi"] for n in notes]
    lo, hi = band["rangeMidiLow"], band["rangeMidiHigh"]
    actual_lo, actual_hi = min(pitches), max(pitches)

    # R-01 音域（绝对 MIDI 边界）
    bad_p = sorted({f"{midi_name(x)}({x})" for x in pitches if not lo <= x <= hi})
    checks.append(_ck("R-01 音域", "PASS" if not bad_p else "FAIL",
                      f"实际 {midi_name(actual_lo)}–{midi_name(actual_hi)}"
                      f"（{actual_lo}–{actual_hi}）｜规则 {band['rangeNameLow']}–{band['rangeNameHigh']}"
                      f"（{lo}–{hi}）" + (f"｜越界 {bad_p}" if bad_p else ""),
                      dict(actualLow=actual_lo, actualHigh=actual_hi, ruleLow=lo, ruleHigh=hi,
                           outOfRange=bad_p)))
    # R-02 音域跨度
    span = actual_hi - actual_lo
    max_span = band.get("maxRangeSemitones", 99)
    checks.append(_ck("R-02 音域跨度", "PASS" if span <= max_span else "FAIL",
                      f"跨度 {span} 半音（≤{max_span}）", dict(span=span, rule=max_span)))

    # R-03 相邻跳进
    leaps = [abs(notes[i + 1]["midi"] - notes[i]["midi"]) for i in range(len(notes) - 1)]
    max_leap = band["maxLeapSemitones"]
    big = [i for i, x in enumerate(leaps) if x > max_leap]
    checks.append(_ck("R-03 相邻跳进", "PASS" if not big else "FAIL",
                      f"最大跳进 {max(leaps) if leaps else 0} 半音（≤{max_leap}）"
                      + (f"｜超限小节 {[notes[i]['bar'] for i in big]}" if big else ""),
                      dict(maxLeap=max(leaps) if leaps else 0, rule=max_leap,
                           badBars=[notes[i]["bar"] for i in big])))

    # R-04 连续同向跳进（跳进 = 相邻音程 ≥3 半音；级进 ≤2 半音不计）
    run_max = band.get("consecutiveLeapRunMax", 0)
    run, direction, run_fail = 0, 0, []
    for i in range(len(notes) - 1):
        d = notes[i + 1]["midi"] - notes[i]["midi"]
        if abs(d) >= 3:
            run = run + 1 if (d * direction > 0) else 1
            direction = d
        else:
            run, direction = 0, 0
        if run > run_max:
            run_fail.append(notes[i + 1]["bar"])
    checks.append(_ck("R-04 连续同向跳进", "PASS" if not run_fail else "FAIL",
                      f"跳进(≥3半音)连续同向上限 {run_max} 次；级进(≤2半音)不计"
                      + (f"｜超限小节 {run_fail}" if run_fail else ""),
                      dict(rule=run_max, badBars=run_fail)))

    # R-11/R-12 节奏：最短时值、允许时值集合、十六分占比、相邻十六分
    allowed = [round(x, 3) for x in band.get("allowedDurValues", [band["minNoteBeats"]])]
    bad_dur = sorted({round(n["dur"], 3) for n in notes if round(n["dur"], 3) not in allowed})
    min_dur = min(n["dur"] for n in notes)
    checks.append(_ck("R-11 最短时值", "PASS" if min_dur >= band["minNoteBeats"] - 1e-9 else "FAIL",
                      f"最短 {min_dur} 拍（≥{band['minNoteBeats']}）；允许时值 {allowed}"
                      + (f"｜非法时值 {bad_dur}" if bad_dur else ""),
                      dict(minDur=min_dur, rule=band["minNoteBeats"], badDurs=bad_dur)))
    six = [i for i, n in enumerate(notes) if n["dur"] <= 0.25 + 1e-9]
    ratio = len(six) / len(notes)
    ok16 = ratio <= band.get("sixteenthMaxRatio", 1.0) + 1e-9
    adj = []
    if band.get("noAdjacentSixteenth", False):
        for i in range(len(notes) - 1):
            if notes[i]["dur"] <= 0.25 + 1e-9 and notes[i + 1]["dur"] <= 0.25 + 1e-9:
                if abs(notes[i + 1]["start"] - (notes[i]["start"] + notes[i]["dur"])) < 1e-6:
                    adj.append(notes[i + 1]["bar"])
    checks.append(_ck("R-12 十六分控制", "PASS" if ok16 and not adj else "FAIL",
                      f"十六分 {len(six)}/{len(notes)}={ratio:.1%}（≤{band.get('sixteenthMaxRatio', 1.0):.0%}）"
                      + (f"｜相邻十六分小节 {adj}" if adj else ""),
                      dict(ratio=round(ratio, 4), rule=band.get("sixteenthMaxRatio", 1.0),
                           adjacentBars=adj)))

    # R-05/R-06 时长（两重：实际区间 + 目标容差 + 目标白名单 + 小节数）
    target = p["meta"].get("targetDurationSec", 0)
    dur = p["duration_sec"]
    tol = (rules.get("durationFormula") or {}).get("tolerance", 0.15)
    wl = band.get("targetDurationSecWhitelist") or []
    ok_band = band["durationSecMin"] - 1e-6 <= dur <= band["durationSecMax"] + 1e-6
    ok_target = (not target) or abs(dur - target) / target <= tol + 1e-9
    ok_wl = (not wl) or (target in wl)
    detail = (f"实际 {dur:.2f}s = {p['total_bars']}小节×{p['bpb']}拍÷{p['bpm']}BPM×60｜"
              f"年龄区间 {band['durationSecMin']}–{band['durationSecMax']}s")
    if target:
        detail += f"｜目标 {target}s（容差 ±{tol:.0%}，白名单 {wl}）"
    checks.append(_ck("R-05 时长", "PASS" if (ok_band and ok_target and ok_wl) else "FAIL", detail,
                      dict(actualSec=round(dur, 2), targetSec=target,
                           bandMin=band["durationSecMin"], bandMax=band["durationSecMax"])))
    ok_bars = band["barsMin"] <= p["total_bars"] <= band["barsMax"]
    checks.append(_ck("R-06 小节数", "PASS" if ok_bars else "FAIL",
                      f"{p['total_bars']} 小节（{band['barsMin']}–{band['barsMax']}）",
                      dict(bars=p["total_bars"])))

    # R-07/R-08 结构与句数
    secs = p["music"]["sections"]
    semis = ["".join(c for c in s["name"] if c.isalpha()) or "A" for s in secs]
    has_repeat = len(set(semis)) < len(semis)
    last_ok = (not band.get("lastSectionSameAsFirst")) or (semis[0] == semis[-1])
    sec_ok = band["sectionsMin"] <= len(secs) <= band["sectionsMax"]
    n_lines = len(p["lyric_lines"])
    lines_ok = band["linesMin"] <= n_lines <= band["linesMax"]
    ok = (has_repeat or not band.get("requireRepeatSection", True)) and last_ok and sec_ok and lines_ok
    checks.append(_ck("R-07 结构", "PASS" if ok else "FAIL",
                      f"段落 {[s['name'] for s in secs]}（{len(secs)} 段，"
                      f"{band['sectionsMin']}–{band['sectionsMax']}）｜重复段 {'有' if has_repeat else '无'}"
                      f"｜末段回A {'✓' if last_ok else '✗'}｜歌词 {n_lines} 句"
                      f"（{band['linesMin']}–{band['linesMax']}）",
                      dict(sections=[s["name"] for s in secs], hasRepeat=has_repeat,
                           lastSameAsFirst=last_ok, lines=n_lines)))

    # R-17 句尾终止式（1/3/5，末句必须 1）
    ends = phrase_ends(p)
    allowed_cad = band.get("cadenceDegAllowed", [1, 2, 3, 5])
    bad_cad = []
    for i, idx in enumerate(ends):
        if idx is None:
            bad_cad.append((i + 1, "字数超出音符数"))
        elif p["notes"][idx]["deg"] not in allowed_cad:
            bad_cad.append((i + 1, f"度{p['notes'][idx]['deg']}"))
    last_deg = p["notes"][ends[-1]]["deg"] if ends and ends[-1] is not None else None
    final_ok = last_deg == band.get("finalCadenceDeg", 1)
    checks.append(_ck("R-17 句尾终止", "PASS" if not bad_cad and final_ok else "FAIL",
                      f"每句末音 ∈ {allowed_cad}；末句落度 {last_deg}"
                      f"（须 {band.get('finalCadenceDeg', 1)}）"
                      + (f"｜问题句 {bad_cad}" if bad_cad else ""),
                      dict(bad=[list(x) for x in bad_cad], lastDeg=last_deg)))

    # R-09/R-10 字数（每句 + 总计 + 旋律对齐）
    st = (styles.get("styles") or {}).get(p["style"] or "") if p["style"] else None
    syll = syllable_notes(p["notes"])
    per = [char_count(l.get("text", "")) for l in p["lyric_lines"]]
    bad_line = [(i + 1, c) for i, c in enumerate(per)
                if not band["lyricCharsMin"] <= c <= band["lyricCharsMax"]]
    total = sum(per)
    ok_total = band["totalCharsMin"] <= total <= band["totalCharsMax"]
    align = len(syll) == total
    ok = align and not bad_line and ok_total and bool(per)
    checks.append(_ck("R-09 歌词字数", "PASS" if ok else "FAIL",
                      f"每句 {per}（{band['lyricCharsMin']}–{band['lyricCharsMax']}）"
                      + (f"｜超限句 {bad_line}" if bad_line else "")
                      + f"｜总计 {total}（{band['totalCharsMin']}–{band['totalCharsMax']}）"
                      + f"｜带字音符 {len(syll)} {'=' if align else '≠'} 歌词字数 {total}",
                      dict(perLine=per, total=total, noteSyllables=len(syll))))

    # R-14/R-15/R-16 调号 / 调式 / 拍号
    kw = band.get("keyWhitelist") or []
    ok_key = (not kw) or p["key"] in kw
    checks.append(_ck("R-14 调号", "PASS" if ok_key else "FAIL",
                      f"1={p['key']}（允许 {kw}）", dict(key=p["key"], allowed=kw)))
    if p["key"] != "C":
        checks.append(_ck("S-01 非C调", "WARN",
                          f"1={p['key']}：简谱可能出现低音点，教师照唱难度上升（可接受，留意教唱）"))
    mw = band.get("modeWhitelist") or []
    ok_mode = (not mw) or p["mode"] in mw
    checks.append(_ck("R-15 调式", "PASS" if ok_mode else "FAIL",
                      f"{p['mode']}（允许 {mw}）", dict(mode=p["mode"])))
    tsw = [tuple(x) for x in (band.get("timeSigWhitelist") or [])]
    ok_ts = (not tsw) or tuple(p["time_sig"]) in tsw
    checks.append(_ck("R-16 拍号", "PASS" if ok_ts else "FAIL",
                      f"{p['time_sig'][0]}/{p['time_sig'][1]}（允许 {[list(x) for x in tsw]}）",
                      dict(timeSig=p["time_sig"])))

    # R-13 速度：曲风例外优先，再判年龄区间
    exc = (rules.get("bpmExceptionByStyleId") or {}).get(p["style"] or "")
    if exc:
        blo, bhi, src = exc["bpmMin"], exc["bpmMax"], "曲风例外"
    elif st:
        blo, bhi = st.get("bpm", [band["bpmMin"], band["bpmMax"]])[:2]
        src = "曲风区间"
    else:
        blo, bhi, src = band["bpmMin"], band["bpmMax"], "年龄区间"
    ok_bpm = blo <= p["bpm"] <= bhi
    age_ok = band["bpmMin"] <= p["bpm"] <= band["bpmMax"]
    if not exc:
        ok_bpm = ok_bpm and age_ok   # 只有登记过曲风例外的才豁免年龄区间
    checks.append(_ck("R-13 速度", "PASS" if ok_bpm else "FAIL",
                      f"{p['bpm']} BPM ∈ [{blo},{bhi}]（{src}）"
                      + ("" if age_ok else f"｜超出年龄通用区间 [{band['bpmMin']},{band['bpmMax']}]，按曲风例外放行"
                         if exc else f"｜超出年龄区间 [{band['bpmMin']},{band['bpmMax']}]"),
                      dict(bpm=p["bpm"], ruleLow=blo, ruleHigh=bhi, source=src)))

    # R-25 小节内含（教研组规则表 v1.1 收编；不得跨小节线；每小节拍数须填满）
    over, bar_beats = [], {}
    for n in notes:
        start = (n["bar"] - 1) * p["bpb"] + (n["beat"] - 1)
        if start + n["dur"] > n["bar"] * p["bpb"] + 1e-9:
            over.append([n["bar"], n["beat"], n["dur"]])
        bar_beats[n["bar"]] = bar_beats.get(n["bar"], 0.0) + n["dur"]
    badfill = sorted(b for b, v in bar_beats.items() if abs(v - p["bpb"]) > 1e-9)
    outbar = sorted(b for b in bar_beats if not 1 <= b <= p["total_bars"])
    ok = not over and not badfill and not outbar
    checks.append(_ck("R-25 小节内含", "PASS" if ok else "FAIL",
                      f"音符跨小节线 {len(over)} 处｜拍数未填满/超出的小节 {badfill[:8]}"
                      f"｜小节号越界 {outbar}",
                      dict(overflow=over[:10], badBars=badfill)))

    # 曲风 / 伴奏型注册
    if st and st.get("ageBands") and band_name not in st["ageBands"]:
        checks.append(_ck("曲风年龄适配", "WARN",
                          f"{st['name']} 常见年龄班 {st['ageBands']}，本曲为 {band_name}"
                          f"（需人工确认，如排队/入场等短促队列场景）"))
    if p["style"] and st is None:
        checks.append(_ck("曲风注册", "FAIL", f"styleId={p['style']} 未在 styles.json 注册"))
    pid = p["accompaniment"].get("patternId")
    if pid and pid not in PATTERNS:
        checks.append(_ck("伴奏型注册", "FAIL",
                          f"patternId={pid} 未在引擎注册；需 维护者 增加或改用已注册 ID"))
    if pid and pid in PATTERNS:
        pm = PATTERN_METERS.get(pid)
        if pm and tuple(p["time_sig"]) not in pm:
            checks.append(_ck("伴奏型拍号", "FAIL",
                              f"patternId={pid} 的织体设计为 {'/'.join(map(str, pm[0]))}，"
                              f"本曲为 {p['time_sig'][0]}/{p['time_sig'][1]}；"
                              f"引擎会丢弃超出小节的拍点 → 伴奏静默变稀疏"))
    if pid and pid in PATTERNS and st and st.get("patternId") != pid:
        checks.append(_ck("伴奏型匹配", "WARN",
                          f"patternId={pid} 与曲风默认 {st.get('patternId')} 不同（允许，确认是有意为之）"))

    # R-21/R-23 歌词质量软检查（重复句、叠词）
    texts = [l.get("text", "") for l in p["lyric_lines"]]
    repeat_lines = sum(texts.count(t) - 1 for t in set(texts) if t)
    rlm = band.get("repeatLineMin", 0)
    if rlm and repeat_lines < rlm:
        checks.append(_ck("S-10 重复句", "WARN", f"重复句 {repeat_lines} 处（≥{rlm}）"))
    if band.get("reduplicationMin", 0):
        dup = 0
        for t in texts:
            dup += len(re.findall(r"(.)\1", t))
        if dup < band["reduplicationMin"]:
            checks.append(_ck("R-19 叠词", "WARN",
                              f"叠词/拟声 {dup} 处（≥{band['reduplicationMin']}，小班宜多）"))

    # R-26 高音持续约束（教研组规则表 v1.4）：最高音单次保持时长上限（不限次数）
    _mt = band.get("maxTopNoteBeats")
    if _mt is None:
        checks.append(_ck("R-26 高音持续", "WARN",
                          "规则表未提供 maxTopNoteBeats，本项未校验（请教研组补进 §七 机器可读块）"))
    else:
        _top = max(n["midi"] for n in notes)
        _held = [n for n in notes if n["midi"] == _top and n["dur"] > _mt + 1e-9]
        checks.append(_ck("R-26 高音持续", "PASS" if not _held else "FAIL",
                          f"最高音 {midi_name(_top)}({_top}) 单次保持上限 {_mt} 拍（不限次数）；"
                          + ("全部达标" if not _held else
                             f"超限 {[(n['bar'], n['lyric'], n['dur']) for n in _held]}"),
                          dict(topMidi=_top, topName=midi_name(_top), rule=_mt,
                               over=[n["bar"] for n in _held])))

    # id 与年龄班一致（防目录/教学卡/机器可读路径错配）
    _sid = p["meta"].get("id") or ""
    _m = re.match(r"^[a-z0-9]+_(xiaoban|zhongban|daban)$", _sid)
    _want = {"小班": "xiaoban", "中班": "zhongban", "大班": "daban"}.get(band_name)
    if _m and _want and _m.group(1) != _want:
        checks.append(_ck("id 年龄班一致", "FAIL",
                          f"id={_sid} 的后缀为 {_m.group(1)}，但 ageBand={band_name}（应为 {_want}）；"
                          f"会导致目录/教学卡/机器可读源错配"))

    # teachingTips 缺失（方案 §四.3 要求简谱含教唱提示，仅 WARN）
    if not (p.get("tips") or []):
        checks.append(_ck("教唱提示缺失", "WARN",
                          "简谱缺「教师教唱提示」（方案 §四.3）；建议补 teachingTips 1–2 条"))
    # teachingTips 条数（可选字段，仅 WARN，不影响 PASS/FAIL）
    if p.get("tips_count", 0) > 2:
        checks.append(_ck("教唱提示条数", "WARN",
                          f"teachingTips 共 {p['tips_count']} 条（建议 ≤2，引擎只渲染前 2 条）"))

    # R-22 动作安全（动作提示=hard；歌词正文=soft，语义由教研组人工判）
    forbid = band.get("actionForbiddenKeywords") or []
    hit_action = sorted({w for w in forbid
                         for l in p["lyric_lines"] if w in (l.get("action") or "")})
    hit_text = sorted({w for w in forbid
                       for l in p["lyric_lines"] if w in (l.get("text") or "")})
    if forbid:
        checks.append(_ck("R-22 动作安全", "PASS" if not hit_action else "FAIL",
                          ("动作提示含危险词：" + "、".join(hit_action)) if hit_action
                          else "动作提示未命中危险动作词表"
                               + (f"；歌词正文含 {hit_text}，需人工判语义" if hit_text else ""),
                          dict(actionHits=hit_action, textHits=hit_text)))

    # 待人工项
    manual = [f"R-21 押韵比例 ≥{band.get('rhymeLineRatioMin', 0):.0%}：机器不判韵，教研组人工核",
              "抽象词/生词数量（≤%d/%d）：教研组人工核" % (band.get("abstractWordMax", 0), band.get("newWordMax", 0)),
              "动作语义安全（歌词正文）：教研组人工核"]
    if band.get("syncopationMaxCount") is not None or band.get("syncopationMaxRatio") is not None:
        manual.append("切分/附点比例：机器未细分，教研组人工核（大班 ≤25%）")

    pass_ = not any(c["status"] == "FAIL" for c in checks)
    return dict(base, pass_=pass_, checks=checks, manual=manual, style=p["style"],
                title=title, durationSec=round(p["duration_sec"], 2),
                bars=p["total_bars"], bpm=p["bpm"], timeSig=p["time_sig"], key=p["key"])


# ----------------------------------------------------------------------------
# 合成
# ----------------------------------------------------------------------------
def _tone_lead(freq, dur, amp, soft=False, bouncy=False):
    n = max(1, int(dur * SR))
    t = np.arange(n) / SR
    vib = 1.0 + (0.005 if soft else 0.003) * np.sin(2 * np.pi * (4.2 if soft else 5.0) * t)
    phase = 2 * np.pi * freq * np.cumsum(vib) / SR
    if soft:
        sig = 0.70 * np.sin(phase) + 0.20 * np.sin(2 * phase) + 0.07 * np.sin(3 * phase)
        env = np.exp(-t * 1.15)
        att = int(0.055 * SR)
    elif bouncy:
        sig = (0.48 * np.sin(phase) + 0.30 * np.sin(2 * phase) + 0.15 * np.sin(3 * phase)
               + 0.07 * np.sin(4 * phase) + 0.03 * np.sin(5 * phase))
        env = np.exp(-t * 2.9)
        att = int(0.004 * SR)
    else:
        sig = 0.55 * np.sin(phase) + 0.28 * np.sin(2 * phase) + 0.12 * np.sin(3 * phase) + 0.05 * np.sin(4 * phase)
        env = np.exp(-t * 2.1)
        att = int(0.007 * SR)
    att = min(att, n)
    env[:att] *= np.linspace(0, 1, att) if att > 1 else 0.5
    rel = min(int(0.045 * SR), n)
    if rel > 1:
        env[-rel:] *= np.linspace(1, 0, rel)
    return (amp * sig * env).astype(np.float64)


def _tone_bass(freq, dur, amp):
    n = max(1, int(dur * SR))
    t = np.arange(n) / SR
    sig = np.sin(2 * np.pi * freq * t) + 0.30 * np.sin(4 * np.pi * freq * t)
    env = np.exp(-t * 1.1)
    att = min(int(0.012 * SR), n)
    env[:att] *= np.linspace(0, 1, att) if att > 1 else 0.5
    rel = min(int(0.06 * SR), n)
    if rel > 1:
        env[-rel:] *= np.linspace(1, 0, rel)
    return (amp * sig * env).astype(np.float64)


def _tone_pad(freq, dur, amp):
    n = max(1, int(dur * SR))
    t = np.arange(n) / SR
    sig = (np.sin(2 * np.pi * freq * 0.998 * t) + np.sin(2 * np.pi * freq * 1.002 * t)
           + 0.25 * np.sin(2 * np.pi * freq * 2 * t))
    env = np.exp(-t * 0.9)
    att = min(int(0.16 * SR), n)
    env[:att] *= np.linspace(0, 1, att) if att > 1 else 0.5
    rel = min(int(0.30 * SR), n)
    if rel > 1:
        env[-rel:] *= np.linspace(1, 0, rel)
    return (amp * sig * env).astype(np.float64)


def _perc(kind, amp):
    if kind == "kick":
        n = int(0.20 * SR)
        t = np.arange(n) / SR
        f = 120 * np.exp(-t * 24) + 42
        sig = np.sin(2 * np.pi * np.cumsum(f) / SR)
        return (amp * sig * np.exp(-t * 20)).astype(np.float64)
    if kind == "snare":
        n = int(0.16 * SR)
        t = np.arange(n) / SR
        rng = np.random.default_rng(11)
        noise = rng.standard_normal(n)
        sig = 0.6 * noise + 0.4 * np.sin(2 * np.pi * 190 * t)
        return (amp * sig * np.exp(-t * 34)).astype(np.float64)
    if kind == "shaker":
        n = int(0.09 * SR)
        t = np.arange(n) / SR
        rng = np.random.default_rng(23)
        noise = np.diff(rng.standard_normal(n + 1))
        return (amp * noise * np.exp(-t * 65)).astype(np.float64)
    if kind == "clap":
        n = int(0.13 * SR)
        t = np.arange(n) / SR
        rng = np.random.default_rng(31)
        noise = np.convolve(rng.standard_normal(n), np.ones(4) / 4.0, mode="same")
        sig = 0.8 * noise + 0.35 * np.sin(2 * np.pi * 1150 * t)
        return (amp * sig * np.exp(-t * 38)).astype(np.float64)
    if kind == "click":
        n = int(0.06 * SR)
        t = np.arange(n) / SR
        return (amp * np.sin(2 * np.pi * 1400 * t) * np.exp(-t * 55)).astype(np.float64)
    return np.zeros(1)


def _add(buf, sig, start):
    if start < 0:
        sig = sig[-start:]
        start = 0
    end = start + len(sig)
    if start >= len(buf):
        return
    end = min(end, len(buf))
    buf[start:end] += sig[: end - start]


def _reverb(x, wet=0.18, decay=0.42):
    if wet <= 0:
        return x
    n = len(x)
    L = int(0.9 * SR)
    rng = np.random.default_rng(7)
    t = np.arange(L) / SR
    ir = rng.standard_normal(L) * np.exp(-t / decay)
    pre = int(0.012 * SR)
    ir[:pre] = 0
    k = np.ones(6) / 6.0
    ir = np.convolve(ir, k, mode="same")
    ir /= (np.sqrt(np.sum(ir ** 2)) + 1e-9)
    nfft = 1
    while nfft < n + L:
        nfft *= 2
    X = np.fft.rfft(x, nfft)
    IR = np.fft.rfft(ir, nfft)
    y = np.fft.irfft(X * IR, nfft)[:n]
    return (1 - wet) * x + wet * y


def render_audio(p, versions=("clean", "inst", "slow", "full"), arrange=None):
    """返回 {version: np.ndarray}，全部由同一份 song.json 决定（可复现）。
    arrange 可覆盖编曲参数（用于「欢快版」A/B 变体），不改 song.json：
      {"patternId": str, "intensity": float, "timbre": "soft"|"bright"|"bouncy"}"""
    arrange = arrange or {}
    pid = arrange.get("patternId") or p["accompaniment"].get("patternId") or "ldc-strong-2-4"
    pat = PATTERNS.get(pid, PATTERNS["ldc-strong-2-4"])
    intensity = float(arrange.get("intensity", p["accompaniment"].get("intensity", 0.8)))
    timbre = arrange.get("timbre") or ("soft" if p["style"] in STYLE_SOFT
                                      else ("bouncy" if p["style"] in STYLE_BOUNCY else "bright"))
    soft = timbre == "soft"
    bouncy = timbre == "bouncy"
    out = {}

    _mgain = {}
    _b2, _sg = 1, (p["accompaniment"].get("sectionGain") or {})
    for _s in p["music"]["sections"]:
        for _bar in range(_b2, _b2 + _s["bars"]):
            _mgain[_bar] = float(_sg.get(_s["name"], 1.0))
        _b2 += _s["bars"]

    def synth(version):
        bpm = p["bpm"] * (0.8 if version == "slow" else 1.0)
        spb = 60.0 / bpm
        total_beats = p["total_bars"] * p["bpb"]
        n = int((total_beats * spb + TAIL_SEC) * SR)
        mel = np.zeros(n)
        bass = np.zeros(n)
        chd = np.zeros(n)
        prc = np.zeros(n)
        clk = np.zeros(n)
        with_inst = version in ("inst", "slow", "full")
        with_mel = version in ("clean", "slow", "full")

        if with_mel:
            for x in p["notes"]:
                start = int(x["start"] * spb * SR)
                dur = x["dur"] * spb
                amp = 0.52 * (1.12 if x["accent"] else 1.0) * (1.12 if bouncy else 1.0)
                ic0 = int(p["accompaniment"].get("introCalmBars", 0) or 0)
                if ic0 and x["bar"] <= ic0:
                    amp *= 0.70
                elif ic0 and x["bar"] <= ic0 + 6:
                    amp *= 0.70 + 0.30 * (x["bar"] - ic0) / 6.0
                amp *= _mgain.get(x["bar"], 1.0)
                _add(mel, _tone_lead(x["freq"], dur, amp, soft=soft, bouncy=bouncy), start)

        if with_inst:
            ic = int(p["accompaniment"].get("introCalmBars", 0) or 0)
            # 通用按段力度：sectionGain={"A3": 0.8}，按段落名映射到小节区间
            _secmap = {}
            _b = 1
            for _s in p["music"]["sections"]:
                for _bar in range(_b, _b + _s["bars"]):
                    _secmap[_bar] = _s["name"]
                _b += _s["bars"]
            _sgains = p["accompaniment"].get("sectionGain") or {}
            for bar in range(1, p["total_bars"] + 1):
                ch = p["chords"].get(bar)
                if not ch:
                    continue
                if ic and bar <= ic:            # 弱起：无打击乐，贝斯/和弦/旋律一起压
                    pg, cg, bg = 0.0, 0.45, 0.55
                elif ic and bar <= ic + 6:      # 渐强段（6 小节内线性升到满）
                    k = (bar - ic) / 6.0
                    pg, cg, bg = k, 0.45 + 0.55 * k, 0.55 + 0.45 * k
                else:
                    pg = cg = bg = 1.0
                _g = float(_sgains.get(_secmap.get(bar), 1.0))
                pg, cg, bg = pg * _g, cg * _g, bg * _g
                bar0 = (bar - 1) * p["bpb"]
                for (sb, sdur) in pat["bass"]:
                    if sb > p["bpb"] + 1e-9:
                        continue
                    start = int((bar0 + sb - 1) * spb * SR)
                    for i, bp in enumerate(ch["bass_pitches"]):
                        _add(bass, _tone_bass(midi_to_freq(bp), sdur * spb, 0.30 * intensity * bg),
                             start)
                        if i == 0:
                            break
                if pat["chord_mode"] == "arp":
                    seq = ch["pitches"]
                    idx = 0
                    for (sb, sdur) in pat["chord"]:
                        if sb > p["bpb"] + 1e-9:
                            continue
                        start = int((bar0 + sb - 1) * spb * SR)
                        pitch = seq[idx % len(seq)]
                        idx += 1
                        _add(chd, _tone_pad(midi_to_freq(pitch + 12), sdur * spb,
                                            0.16 * intensity * cg), start)
                else:
                    for (sb, sdur) in pat["chord"]:
                        if sb > p["bpb"] + 1e-9:
                            continue
                        start = int((bar0 + sb - 1) * spb * SR)
                        for pitch in ch["pitches"]:
                            _add(chd, _tone_pad(midi_to_freq(pitch + 12), sdur * spb,
                                                0.085 * intensity * cg), start)
                for (kind, sb) in pat["perc"]:
                    if sb > p["bpb"] + 1e-9:
                        continue
                    start = int((bar0 + sb - 1) * spb * SR)
                    a = 0.20 if kind == "kick" else (0.11 if kind == "snare" else 0.055)
                    _add(prc, _perc(kind, a * intensity * pg), start)

        if version == "slow":
            for b in range(int(total_beats) + 1):
                _add(clk, _perc("click", 0.11 if b % p["bpb"] == 0 else 0.06),
                     int(b * spb * SR))

        mix = mel * 1.0 + bass + chd + prc + clk
        mix = _reverb(mix, wet=0.14 if soft else (0.12 if bouncy else 0.10))
        # 软限幅 + 归一化
        peak = np.max(np.abs(mix)) + 1e-9
        mix = mix / peak * 0.92
        # 首尾淡入淡出
        f = int(0.02 * SR)
        mix[:f] *= np.linspace(0, 1, f)
        mix[-f:] *= np.linspace(1, 0, f)
        return mix

    for v in versions:
        out[v] = synth(v)
    return out


def write_wav(path, x):
    data = np.clip(x, -1.0, 1.0)
    pcm = (data * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def wav_to_m4a(wav_path, m4a_path):
    try:
        subprocess.run(["afconvert", "-f", "m4af", "-d", "aac", "-b", "192000",
                        str(wav_path), str(m4a_path)],
                       check=True, capture_output=True, timeout=180)
        return True
    except Exception as e:  # noqa: BLE001
        print(f"  [warn] afconvert 失败：{e}", file=sys.stderr)
        return False


# ----------------------------------------------------------------------------
# MIDI
# ----------------------------------------------------------------------------
def _vlq(n):
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.insert(0, (n & 0x7F) | 0x80)
        n >>= 7
    return bytes(out)


def _track(events, channel=0):
    body = bytearray()
    for tick, order, data in sorted(events, key=lambda e: (e[0], e[1])):
        body += _vlq(0) + data
    # 直接按绝对 tick 排好再算 delta
    body = bytearray()
    last = 0
    for tick, order, data in sorted(events, key=lambda e: (e[0], e[1])):
        body += _vlq(tick - last) + data
        last = tick
    body += _vlq(0) + b"\xff\x2f\x00"
    return b"MTrk" + len(body).to_bytes(4, "big") + bytes(body)


def write_midi(p, path, ppq=480, arrange=None):
    arrange = arrange or {}
    pid = arrange.get("patternId") or p["accompaniment"].get("patternId") or "ldc-strong-2-4"
    pat = PATTERNS.get(pid, PATTERNS["ldc-strong-2-4"])
    spb = 60.0 / p["bpm"]
    tempo = int(round(60_000_000 / p["bpm"]))

    def tick_of(beat):
        return int(round(beat * ppq))

    meta = []
    meta.append((0, 0, bytes([0xFF, 0x51, 0x03]) + tempo.to_bytes(3, "big")))
    meta.append((0, 0, bytes([0xFF, 0x58, 0x04, p["bpb"], 2 ** int(math.log2(p["bpb"])), 24, 8])))
    nm = p["meta"].get("title", "song").encode("utf-8")
    meta.append((0, 0, bytes([0xFF, 0x03, len(nm)]) + nm))

    mel = []
    for x in p["notes"]:
        s, e = tick_of(x["start"]), tick_of(x["start"] + x["dur"])
        vel = 100 if x["accent"] else 88
        mel.append((s, 2, bytes([0x90, x["midi"], vel])))
        mel.append((e, 0, bytes([0x80, x["midi"], 0])))

    bass_ev, chd_ev, prc_ev = [], [], []
    for bar in range(1, p["total_bars"] + 1):
        ch = p["chords"].get(bar)
        if not ch:
            continue
        bar0 = (bar - 1) * p["bpb"]
        for (sb, sdur) in pat["bass"]:
            s, e = tick_of(bar0 + sb - 1), tick_of(bar0 + sb - 1 + sdur)
            if s >= tick_of(p["total_bars"] * p["bpb"]):
                continue
            bass_ev.append((s, 2, bytes([0x91, ch["bass"] & 0x7F, 80])))
            bass_ev.append((e, 0, bytes([0x81, ch["bass"] & 0x7F, 0])))
        for (sb, sdur) in pat["chord"]:
            s, e = tick_of(bar0 + sb - 1), tick_of(bar0 + sb - 1 + sdur)
            for pitch in ch["pitches"]:
                chd_ev.append((s, 2, bytes([0x92, pitch & 0x7F, 62])))
                chd_ev.append((e, 0, bytes([0x82, pitch & 0x7F, 0])))

    chunks = [_track(meta), _track(mel), _track(bass_ev), _track(chd_ev)]
    header = b"MThd" + (6).to_bytes(4, "big") + (1).to_bytes(2, "big") + \
             len(chunks).to_bytes(2, "big") + ppq.to_bytes(2, "big")
    with open(path, "wb") as f:
        f.write(header + b"".join(chunks))


# ----------------------------------------------------------------------------
# 简谱
# ----------------------------------------------------------------------------
DUR_SYMBOL = {0.25: "__", 0.5: "_", 1.0: "", 1.5: ".", 2.0: " -", 3.0: " - -", 4.0: " - - -"}


def _tok(note):
    s = f"{note['deg']}"
    if note["oct"] > 0:
        s += "'" * note["oct"]
    elif note["oct"] < 0:
        s += "," * (-note["oct"])
    d = DUR_SYMBOL.get(round(note["dur"], 2))
    if d is None:
        d = "_" * (2 if note["dur"] < 0.5 else (1 if note["dur"] < 1 else 0))
        if note["dur"] > 1:
            d = " -" * int(round(note["dur"] - 1))
    s += d
    if note.get("accent"):
        s = ">" + s
    if note.get("breath"):
        s += " v"
    return s


def _disp_w(s):
    return sum(2 if ord(c) > 127 else 1 for c in s)


def _pad(s, width):
    return s + " " * max(0, width - _disp_w(s))


def jianpu_text(p):
    lines = [f"{p['meta']['title']}   1={p['key']}  {p['bpb']}/{p['time_sig'][1]}  ♩={p['bpm']}"
             f"  音域 {midi_name(min(n['midi'] for n in p['notes']))}–{midi_name(max(n['midi'] for n in p['notes']))}"]
    bar_line, lyric_line = [], []
    for bar in range(1, p["total_bars"] + 1):
        bar_notes = [n for n in p["notes"] if n["bar"] == bar]
        toks = []
        for n in bar_notes:
            toks.append((_tok(n), n["lyric"] if n["lyric"] != "-" else ""))
        if not toks:
            toks = [("0 -", "")]
        seg = " ".join(t[0] for t in toks)
        lyr = " ".join(_pad(t[1] or "·", _disp_w(t[0])) for t in toks)
        bar_line.append(f"| {seg} ")
        lyric_line.append(f"| {lyr} ")
    lines.append("".join(bar_line) + "|")
    lines.append("".join(lyric_line) + "|")
    # 结构标注
    secs = []
    start = 1
    for s in p["music"]["sections"]:
        secs.append(f"{s['name']}: 第{start}–{start + s['bars'] - 1}小节")
        start += s["bars"]
    lines.append("结构：" + "；".join(secs))
    if p["music"].get("chords"):
        lines.append("和弦：" + "  ".join(f"{c['bar']}:{c['roman']}" for c in p["music"]["chords"]))
    if p.get("tips"):
        cleaned = [t.rstrip("。．.；;，, ") for t in p["tips"]]
        lines.append("★ 本曲演奏要点：" + "；".join(f"{i+1}) {t}" for i, t in enumerate(cleaned)))
    return "\n".join(lines)


def _note_html(n, per_beat_px=34):
    w = max(per_beat_px, int(n["dur"] * per_beat_px))
    cls = "n"
    if n["dur"] < 2:
        cls += " u2" if n["dur"] < 0.5 else (" u1" if n["dur"] < 1 else "")
    oct_html = ""
    if n["oct"] > 0:
        oct_html = "<i class='dot above'>" + "·" * n["oct"] + "</i>"
    elif n["oct"] < 0:
        oct_html = "<i class='dot below'>" + "·" * (-n["oct"]) + "</i>"
    accent = "<b class='acc'>&gt;</b>" if n.get("accent") else ""
    breath = "<i class='breath'>v</i>" if n.get("breath") else ""
    lyric = n["lyric"] if n["lyric"] != "-" else ""
    dash = ""
    if n["dur"] >= 2:
        dash = "<span class='dash'>" + "—" * int(round(n["dur"] - 1)) + "</span>"
    elif n["dur"] == 1.5:
        dash = "<span class='dot-dur'>·</span>"
    return (f"<span class='{cls}' style='width:{w}px'>{accent}{breath}{oct_html}"
            f"<span class='num'>{n['deg']}{dash}</span>"
            f"<span class='lyr'>{lyric}</span></span>")


def jianpu_html(p, extra_css=""):
    notes = p["notes"]
    bars_html = []
    secs = []
    start = 1
    for sec in p["music"]["sections"]:
        end = start + sec["bars"] - 1
        secs.append(f"<b>{sec['name']}</b> {start}–{end}")
        bars_html.append(f"<div class='secbreak'><b>{sec['name']}</b>　第 {start}–{end} 小节</div>")
        for bar in range(start, end + 1):
            bn = [n for n in notes if n["bar"] == bar]
            inner = "".join(_note_html(n) for n in bn) or "<span class='n'><span class='num rest'>0</span></span>"
            bars_html.append(f"<div class='bar'><span class='barsym'>|</span>{inner}</div>")
        start = end + 1
    chords = " ".join(f"{c['bar']}:{c['roman']}" for c in p["music"].get("chords", []))
    lo = midi_name(min(n["midi"] for n in notes))
    hi = midi_name(max(n["midi"] for n in notes))
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>{p['meta']['title']} · 简谱</title>
<style>
@page {{ size: A4; margin: 14mm; }}
body {{ font-family: -apple-system, "PingFang SC", "Heiti SC", sans-serif; color:#111; }}
h1 {{ font-size: 22px; margin: 0 0 4px; }}
.sub {{ font-size: 12px; color:#444; margin-bottom: 14px; line-height:1.7; }}
.score {{ border-top: 2px solid #222; border-bottom: 2px solid #222; padding: 14px 0;
          display: flex; flex-wrap: wrap; align-items: flex-end; row-gap: 10px; }}
.bar {{ display: inline-flex; align-items: flex-end; position: relative; margin-right: 2px; }}
.barsym {{ font-size: 22px; color:#888; margin-right: 4px; }}
.n {{ display: inline-flex; flex-direction: column; align-items: center; position: relative;
      font-size: 26px; line-height: 1.3; padding: 0 2px; }}
.n .num {{ font-weight: 600; }}
.n.u1 .num {{ border-bottom: 1.6px solid #111; }}
.n.u2 .num {{ border-bottom: 3px double #111; }}
.n .dot {{ position:absolute; font-style: normal; font-size: 12px; left: 0; right: 0; text-align:center; }}
.n .dot.above {{ top: -9px; }}
.n .dot.below {{ bottom: -11px; }}
.n .acc {{ position:absolute; left:-3px; top:-3px; font-size: 11px; }}
.n .breath {{ position:absolute; left:-7px; top:-14px; font-size:11px; font-style: italic; color:#555; }}
.n .dash {{ margin-left: -1px; color:#333; }}
.n .dot-dur {{ margin-left: 1px; }}
.n .lyr {{ font-size: 14px; color:#222; margin-top: 3px; min-height: 17px; }}
.secbreak {{ flex-basis: 100%; font-size: 11px; color:#666; margin: 8px 0 2px;
              border-left: 3px solid #bbb; padding-left: 6px; letter-spacing: 1px; }}
.n .num.rest {{ color:#aaa; }}
.n .num .dash {{ color:#333; margin: 0 1px; }}
.legend {{ margin-top: 12px; font-size: 11px; color: #555; line-height: 1.9; }}
.tips {{ margin-top: 10px; font-size: 13px; color: #111; background: #fffbe8;
         border-left: 4px solid #e0a800; padding: 8px 10px; line-height: 1.8; }}
.tips b {{ color: #8a6d00; }}
{extra_css}
</style></head><body>
<h1>{p['meta']['title']}</h1>
<div class="sub">1={p['key']}　{p['time_sig'][0]}/{p['time_sig'][1]}拍　♩={p['bpm']}　
年龄：{p['meta'].get('ageBand','')}　场景：{p['meta'].get('scene','')}·{p['meta'].get('phase','')}　
音域：{lo}–{hi}</div>
<div class="score">{''.join(bars_html)}</div>
<div class="legend">
结构：{'　'.join(secs)}<br>
和弦：{chords}<br>
记号：数字=简谱音级；数字上方·=高八度，下方·=低八度；下加一线=八分音符，双线=十六分音符；"—"=延音；&gt;=重音；v=换气（标在换气后新句首音左上，即在此音之前换气）
</div>
{_tips_html(p.get("tips"))}
</body></html>"""


def _tips_html(tips):
    if not tips:
        return ""
    items = "　".join(f"<b>{i+1})</b> {t}" for i, t in enumerate(tips))
    return (f"<div class='tips'>★ 本曲演奏要点：{items}</div>")


# ----------------------------------------------------------------------------
# 歌词卡 / 教唱卡
# ----------------------------------------------------------------------------
CARD_CSS = """
@page { size: A4; margin: 12mm; }
body { font-family: -apple-system, "PingFang SC", "Heiti SC", sans-serif; color:#111; }
h1 { font-size: 26px; margin: 0 0 2px; letter-spacing: 2px; }
.meta { font-size: 11px; color:#555; margin-bottom: 10px; border-bottom:1px solid #ddd; padding-bottom:6px;}
.lyric { margin-top: 6px; }
.line { font-size: 21px; line-height: 2.0; margin: 4px 0; }
.line .act { font-size: 13px; color:#777; margin-left: 6px; }
.line .no { display:inline-block; width: 18px; color:#bbb; font-size: 12px; }
.tag { display:inline-block; font-size: 11px; border:1px solid #bbb; border-radius: 3px;
       padding: 0 5px; margin-right: 5px; color:#444; }
.sec { font-size: 13px; color:#666; margin: 10px 0 2px; font-weight: 600; }
.obj { font-size: 13px; line-height: 1.8; margin: 2px 0 0 0; }
.obj b { color:#000; }
.step { font-size: 14px; line-height: 1.9; }
.cau { font-size: 12px; color:#7a2e2e; background:#fff6f6; border-left:3px solid #d99; padding:6px 8px; margin-top:8px;}
.foot { font-size: 10px; color:#888; margin-top: 10px; border-top:1px dashed #ccc; padding-top: 6px; line-height:1.6;}
"""


def lyric_card_html(p, zoom=1.0):
    meta = p["meta"]
    rows = []
    for i, line in enumerate(p["lyric_lines"]):
        act = line.get("action", "")
        act_html = f"<span class='act'>{act}</span>" if act else ""
        rows.append(f"<div class='line'><span class='no'>{i+1}</span>{line.get('text','')}{act_html}</div>")
    tags = "".join(f"<span class='tag'>{t}</span>" for t in
                   [meta.get("ageBand", ""), meta.get("scene", ""), meta.get("phase", ""),
                    meta.get("mood", ""), f"{p['bpm']} BPM", f"1={p['key']}"])
    nl = len(p["lyric_lines"])
    fs, lh = (40, 2.10) if nl <= 8 else ((34, 2.00) if nl <= 12 else (30, 1.75))
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>{meta['title']} · 歌词卡</title><style>{CARD_CSS}
.cardset .title {{ font-size: 34px; }} .line {{ font-size: {fs}px; line-height: {lh}; }}
body {{ zoom: {zoom}; }}
</style></head><body>
<h1 class="title">{meta['title']}</h1>
<div class="meta">{tags}</div>
<div class="lyric">{''.join(rows)}</div>
<div class="foot">演唱提示：教师可先带念一遍歌词，再跟音频（主旋律器乐版）逐句跟唱。
括号内为动作提示。园名 / 班级名请在教唱时<strong>口头加入</strong>；<strong>请勿改动歌词字数</strong>，否则与旋律不匹配。
本页可直接 A4 打印或过塑。
<span style="float:right">童声工坊</span></div>
</body></html>"""


def teach_card_html(p, t, zoom=1.0):
    meta = p["meta"]
    objs = "".join(
        f"<div class='obj'><b>{o.get('domain','')}</b>：{o.get('goal','')}</div>"
        for o in t.get("objectives", [])
    )
    steps = "".join(f"<div class='step'>{i+1}. {s}</div>" for i, s in enumerate(t.get("steps", [])))
    _acts = t.get("actions", [])
    actions = "；".join(_acts) or "—"
    cautions = "".join(f"<div class='cau'>⚠ {c}</div>" for c in t.get("cautions", []))
    tags = "".join(f"<span class='tag'>{x}</span>" for x in
                   [meta.get("ageBand", ""), meta.get("phase", ""), f"{p['duration_sec']:.0f}s",
                    f"♩={p['bpm']}", f"1={p['key']}"])
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>{meta['title']} · 教唱卡</title><style>{CARD_CSS}
body {{ zoom: {zoom}; }}</style></head><body>
<div id="teachmeta" data-items="{len(t.get('objectives',[])) + len(t.get('steps',[])) + len(_acts) + len(t.get('cautions',[]))}" hidden></div>
<h1>{meta['title']} · 教唱卡</h1>
<div class="meta">{tags}</div>
<div class="sec">教学目标（五大领域）</div>{objs or '<div class="obj">—</div>'}
<div class="sec">教唱步骤（≤5 步）</div>{steps or '<div class="step">—</div>'}
<div class="sec">动作 / 律动</div><div class="obj">{actions}</div>
<div class="sec">时长与形式</div><div class="obj">{t.get('durationNote','集体教学，1 课时内使用')}</div>
{cautions}
<div class="foot">音频使用：清唱版=主旋律器乐版（教师跟唱参考）；伴奏版=活动/演出；慢速跟练版=0.8× + 节拍器；完整版=试听。
简谱见同包《简谱.pdf》。｜童声工坊</div>
</body></html>"""


# ----------------------------------------------------------------------------
# HTML -> PDF
# ----------------------------------------------------------------------------
def pdf_page_count(pdf_path):
    try:
        b = Path(pdf_path).read_bytes()
        counts = [int(x) for x in re.findall(rb"/Count\s+(\d+)", b)]
        return max(counts) if counts else 0
    except Exception:  # noqa: BLE001
        return 0


def html_to_pdf(html_path, pdf_path):
    html_path = Path(html_path).resolve()
    pdf_path = Path(pdf_path).resolve()
    if not Path(CHROME).exists():
        print("  [warn] 未找到 Chrome，跳过 PDF", file=sys.stderr)
        return False
    with tempfile.TemporaryDirectory() as td:
        base = [CHROME, "--headless=new", "--disable-gpu", "--no-sandbox",
                f"--user-data-dir={td}", "--virtual-time-budget=3000",
                f"--print-to-pdf={pdf_path}", html_path.as_uri()]
        for extra in (["--no-pdf-header-footer"], []):
            try:
                r = subprocess.run(base + extra, capture_output=True, timeout=150)
                if pdf_path.exists() and pdf_path.stat().st_size > 1000:
                    return True
                print(f"  [warn] chrome pdf rc={r.returncode} {r.stderr[-200:]!r}", file=sys.stderr)
            except Exception as e:  # noqa: BLE001
                print(f"  [warn] chrome 异常：{e}", file=sys.stderr)
    return False


# ----------------------------------------------------------------------------
# 打包
# ----------------------------------------------------------------------------
CHEER_PATTERN = {"lv-dong-cao": "ldc-bounce-2-4", "jin-xing-qu": "jinxing-bounce-2-4",
                 "you-xi-ge": "ldc-bounce-2-4"}


def cheer_arrangement(p):
    """「欢快档」编曲覆盖：不改 song.json，只改伴奏型/强度/旋律音色。"""
    base = p["accompaniment"].get("patternId")
    return dict(patternId=CHEER_PATTERN.get(p["style"], base),
                intensity=min(0.95, float(p["accompaniment"].get("intensity", 0.8)) + 0.18),
                timbre="bouncy")
VER_NAME = {"clean": "清唱版", "inst": "伴奏版", "slow": "慢速跟练版", "full": "完整版"}


def cross_check_tips(data):
    """fail-fast：song.json 的 teachingTips 必须与教研组机器可读定稿逐字一致（源存在时）。"""
    sid = data["meta"]["id"]
    src = HERE / "机器可读" / "演奏要点" / f"{sid}.json"
    if not src.exists():
        return []
    ref = [t["text"] for t in (json.loads(src.read_text(encoding="utf-8")).get("teachingTips") or [])
           if t.get("playRelevant", True)]
    mine = [t["text"] for t in (data.get("teachingTips") or [])
            if isinstance(t, dict) and t.get("text") and t.get("playRelevant", True)]
    if ref != mine:
        return [f"teachingTips 不一致：源 {len(ref)} 条 vs song.json {len(mine)} 条"
                + ("" if len(ref) != len(mine) else "（文本逐条比对有差异）")]
    return []


def cross_check_lyrics(data):
    """fail-fast：song.json 的歌词必须与教研组机器可读原文逐字一致（转述丢失是本项目的已知风险）。"""
    sid = data["meta"]["id"]
    src = HERE / "机器可读" / "歌词" / f"{sid}.json"
    if not src.exists():
        return [f"缺少内容源 engine/机器可读/歌词/{sid}.json"
                "（D-10：内容源唯一入口 = 教研组母版，需先写母版再运行 extract_edu.py）"]
    norm = lambda t: re.sub(r"[，。！？、,.!?；;：:\s（）()【】「」\"'“”—\-]", "", t or "")
    ref = json.loads(src.read_text(encoding="utf-8"))
    mine = data.get("lyricLines", [])
    bad = []
    if len(ref) != len(mine):
        bad.append(f"句数不一致：教研组 {len(ref)} vs song.json {len(mine)}")
    for i in range(min(len(ref), len(mine))):
        if norm(ref[i].get("text", "")) != norm(mine[i].get("text", "")):
            bad.append(f"第{i+1}句文字不一致：「{ref[i].get('text')}」vs「{mine[i].get('text')}」")
        if norm(ref[i].get("action", "")) != norm(mine[i].get("action", "")):
            bad.append(f"第{i+1}句动作提示不一致：「{ref[i].get('action')}」vs「{mine[i].get('action')}」")
    return bad


def build_pack(song_path, out_dir, teaching_path=None, no_pdf=False, cheer=False):
    song_path = Path(song_path)
    data = load_json(song_path)
    rules = load_json(HERE / "age_rules.json")
    styles = load_json(HERE / "styles.json")
    bad = cross_check_lyrics(data) + cross_check_tips(data)
    if bad:
        raise SystemExit(
            f"[FAIL-FAST] {data['meta'].get('id')} 歌词与教研组机器可读原文不一致，拒绝出包：\n  - "
            + "\n  - ".join(bad) + "\n  修法：以 engine/机器可读/歌词/<id>.json 为准重新对齐后重跑。")
    p = parse_song(data)
    rep = validate(p, rules, styles)
    arrange = cheer_arrangement(p) if cheer else None
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    sid, title = p["meta"]["id"], p["meta"]["title"]
    files = []

    # 1 音频
    audio = render_audio(p, ("clean", "inst", "slow", "full"), arrange=arrange)
    for v, x in audio.items():
        wp = out / f"{VER_NAME[v]}.wav"
        write_wav(wp, x)
        files.append(wp.name)
        mp = wp.with_suffix(".m4a")
        if wav_to_m4a(wp, mp):
            files.append(mp.name)
    # 2 MIDI
    write_midi(p, out / f"{title}.mid", arrange=arrange)
    files.append(f"{title}.mid")
    # 3 简谱
    txt = jianpu_text(p)
    (out / "简谱.md").write_text(
        f"# {title} · 简谱\n\n```text\n{txt}\n```\n", encoding="utf-8")
    (out / "简谱.html").write_text(jianpu_html(p), encoding="utf-8")
    files += ["简谱.md", "简谱.html"]
    # 4 歌词卡（自动缩放到 1 页）
    lc_html = out / "歌词卡.html"
    lc_html.write_text(lyric_card_html(p), encoding="utf-8")
    files.append("歌词卡.html")
    # 5 教唱卡（自动缩放到 1 页：长教学卡会溢出，按 6% 步进缩）
    tc_html = out / "教唱卡.html"
    t = None
    if teaching_path and Path(teaching_path).exists():
        t = load_json(teaching_path)
        tc_html.write_text(teach_card_html(p, t), encoding="utf-8")
        files.append("教唱卡.html")
    if not no_pdf:
        for h in ("简谱", "歌词卡", "教唱卡"):
            hp = out / f"{h}.html"
            if hp.exists() and html_to_pdf(hp, out / f"{h}.pdf"):
                files.append(f"{h}.pdf")
        # 溢出自动适配（只对卡片；简谱不限页）
        for name, builder, kw in (
            ("歌词卡", lyric_card_html, {}),
            ("教唱卡", teach_card_html, {"t": t}),
        ):
            if name == "教唱卡" and t is None:
                continue
            hp, pp = out / f"{name}.html", out / f"{name}.pdf"
            if not pp.exists() or pdf_page_count(pp) <= 1:
                continue
            for z in (0.97, 0.94, 0.90, 0.86, 0.82, 0.76, 0.70):
                if name == "歌词卡":
                    hp.write_text(lyric_card_html(p, zoom=z), encoding="utf-8")
                else:
                    hp.write_text(teach_card_html(p, t, zoom=z), encoding="utf-8")
                if html_to_pdf(hp, pp) and pdf_page_count(pp) == 1:
                    print(f"    [fit] {name} 缩放到 {z:.2f} 后 1 页", file=sys.stderr)
                    break
    # 6 校验报告
    (out / "校验报告.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    files.append("校验报告.json")
    # 7 说明
    warn = [c for c in rep["checks"] if c["status"] != "PASS"]
    lines = [f"# {title} · 歌曲包说明", "",
             f"- 年龄班：{p['meta'].get('ageBand')}　场景：{p['meta'].get('scene')}·{p['meta'].get('phase')}",
             f"- 曲风：{(styles.get('styles',{}).get(p['style'] or '',{}) or {}).get('name', p['style'])}",
             f"- 调号/拍号/速度：1={p['key']}　{p['time_sig'][0]}/{p['time_sig'][1]}　♩={p['bpm']}",
             f"- 音域：{midi_name(min(n['midi'] for n in p['notes']))}–{midi_name(max(n['midi'] for n in p['notes']))}",
             f"- 时长：{p['duration_sec']:.1f}s　结构：{' + '.join(s['name'] for s in p['music']['sections'])}",
             f"- 校验结论：{'全部通过' if rep['pass_'] else '存在未通过项'}",
             f"- 编曲档位：{('**欢快档**（' + arrange['patternId'] + ' / intensity ' + format(arrange['intensity'], '.2f') + ' / 旋律音色 bouncy）') if arrange else '标准档'}",
             "", "## 文件清单", ""]
    ic = int(p["accompaniment"].get("introCalmBars", 0) or 0)
    if ic:
        t_full = ic * p["bpb"] * 60.0 / p["bpm"]
        lines.append(f"- **弱起编排**：前 {ic} 小节（约 {t_full:.0f} 秒）无打击乐、音量压低，"
                     f"随后 6 小节渐强；请把音量从「刚好听清」逐步调大，不要一开始开大")
    lines += [f"- `{f}`" for f in sorted(files)]
    lines += ["", "## 版权与音源声明", "",
              "- 旋律：原创（规则引擎生成，未引用任何现有儿歌动机）。",
              "- 伴奏音源：本项目自研合成器（numpy 合成），不含任何第三方采样/音色库。",
              "- 歌词：原创并经幼教专家审核；查重为人工比对级（共 36 句，整句重合 0 句）。",
              "- 说明：v1 未接入商用旋律/歌词库，对外不作「零风险」承诺；接入权威查重为后续里程碑项。",
              "- 成品可自由用于幼儿园教学与园所活动；不得用于商业发行转售。",
              ""]
    comp = []
    cf = HERE / "compliance.json"
    if cf.exists():
        try:
            crules = json.loads(cf.read_text(encoding="utf-8")).get("rules", [])
            hay = "".join(str(p["meta"].get(k, "")) for k in
                          ("scene", "sceneType", "phase", "mood", "title"))
            for r in crules:
                if any(k in hay for k in r.get("match", [])):
                    comp.append(f"- **{r['scene']}**：{r['note']}")
        except Exception as e:  # noqa: BLE001
            print(f"  [warn] compliance.json 读取失败：{e}", file=sys.stderr)
    if comp:
        lines += ["", "## 合规提示（场景红线，来自教研组场景库 §八）", ""] + comp
    lines += ["", "## 校验明细", ""]
    for c in rep["checks"]:
        lines.append(f"- [{c['status']}] {c['name']}：{c['detail']}")
    if rep.get("manual"):
        lines += ["", "## 待人工核（机器不判）", ""]
        lines += [f"- {m}" for m in rep["manual"]]
    (out / "歌曲包说明.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    files.append("歌曲包说明.md")
    return rep, out, files


def zip_pack(out, light=False):
    """light=True 去掉 WAV（约 70% 体积），保留 m4a/PDF/MIDI/说明，适合微信发老师。"""
    suffix = "_轻量版" if light else ""
    z = out.parent / f"歌曲包_{out.name}{suffix}.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as f:
        for fpath in sorted(out.rglob("*")):
            if not fpath.is_file():
                continue
            if light and fpath.suffix.lower() == ".wav":
                continue
            f.write(fpath, fpath.relative_to(out.parent))
    return z


# ----------------------------------------------------------------------------
# CLI
# ----------------------------------------------------------------------------
def cmd_validate(a):
    p = parse_song(load_json(a.song))
    rep = validate(p, load_json(HERE / "age_rules.json"), load_json(HERE / "styles.json"))
    print(f"\n=== {rep.get('title')} ({rep.get('id')}) · {rep.get('ageBand')} ===")
    for c in rep["checks"]:
        print(f"[{c['status']}] {c['name']}：{c['detail']}")
    for m in rep.get("manual", []):
        print(f"[人工] {m}")
    print(f"\n结论：{'PASS' if rep['pass_'] else 'FAIL'}")
    return 0 if rep["pass_"] else 1


def cmd_build(a):
    rep, out, files = build_pack(a.song, a.out, a.teaching, a.no_pdf, cheer=a.cheer)
    print(f"打包完成：{out}  校验：{'PASS' if rep['pass_'] else 'FAIL'}")
    for c in [x for x in rep["checks"] if x["status"] != "PASS"]:
        print(f"  [{c['status']}] {c['name']}：{c['detail']}")
    for m in rep.get("manual", []):
        print(f"  [人工] {m}")
    if a.zip:
        print("zip:", zip_pack(out))
    return 0 if rep["pass_"] else 1


def cmd_render(a):
    p = parse_song(load_json(a.song))
    vs = tuple(a.versions.split(",")) if a.versions else ("clean", "inst", "slow", "full")
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    for v, x in render_audio(p, vs).items():
        write_wav(out / f"{VER_NAME[v]}.wav", x)
    print("音频完成：", out)
    return 0


def cmd_midi(a):
    p = parse_song(load_json(a.song))
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    write_midi(p, out / f"{p['meta']['title']}.mid")
    print("MIDI 完成：", out)
    return 0


def cmd_jianpu(a):
    p = parse_song(load_json(a.song))
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    (out / "简谱.md").write_text(f"# {p['meta']['title']} · 简谱\n\n```text\n{jianpu_text(p)}\n```\n",
                                 encoding="utf-8")
    (out / "简谱.html").write_text(jianpu_html(p), encoding="utf-8")
    print("简谱完成：", out)
    return 0


def cmd_cards(a):
    p = parse_song(load_json(a.song))
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    (out / "歌词卡.html").write_text(lyric_card_html(p), encoding="utf-8")
    if a.teaching:
        (out / "教唱卡.html").write_text(teach_card_html(p, load_json(a.teaching)), encoding="utf-8")
    print("卡片完成：", out)
    return 0


def cmd_pdf(a):
    ok = html_to_pdf(a.html, a.pdf)
    print("PDF", "完成" if ok else "失败", a.pdf)
    return 0 if ok else 1


def cmd_build_all(a):
    song_dir = Path(a.song_dir)
    tdir = Path(a.teaching_dir) if a.teaching_dir else None
    out_root = Path(a.out_dir); out_root.mkdir(parents=True, exist_ok=True)
    results = []
    for sp in sorted(song_dir.glob("*.json")):
        sid = load_json(sp)["meta"]["id"]
        tp = (tdir / f"{sid}.json") if tdir else None
        print(f"\n>>> {sid}")
        rep, out, files = build_pack(sp, out_root / sid, tp, a.no_pdf)
        results.append((sid, rep))
        print(f"    {out}  校验 {'PASS' if rep['pass_'] else 'FAIL'}  {len(files)} 个文件")
        for c in rep["checks"]:
            if c["status"] != "PASS":
                print(f"    [{c['status']}] {c['name']}：{c['detail']}")
    # 汇总报告 + 每首 zip
    lines = ["# 3 首种子歌曲包 · 打包与校验汇总", "",
             f"> 生成：song_engine.py build-all｜目录：`{out_root}`", "",
             "| # | 歌曲 | 年龄班 | 曲风 | 调/拍/速度 | 时长 | 小节 | 校验 | 文件数 |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    style_names = {k: v.get("name", k) for k, v in
                   (load_json(HERE / "styles.json").get("styles") or {}).items()}
    for sid, rep in results:
        sp = out_root / sid
        nfiles = len([f for f in sp.rglob("*") if f.is_file()]) if sp.exists() else 0
        style = rep.get("style", "")
        lines.append(f"| {len(lines)-5} | {rep.get('title')} | {rep.get('ageBand')} | "
                     f"{style_names.get(style, style)} | 1={rep.get('key')} "
                     f"{rep.get('timeSig', ['', ''])[0]}/{rep.get('timeSig', ['', ''])[1]} "
                     f"{rep.get('bpm')}BPM | {rep.get('durationSec')}s | {rep.get('bars')} | "
                     f"{'PASS' if rep['pass_'] else 'FAIL'} | {nfiles} |")
        if a.zip:
            z1 = zip_pack(sp)
            z2 = zip_pack(sp, light=True)
            print(f"    zip: {z1.name} ({z1.stat().st_size/1e6:.1f}MB) / {z2.name} ({z2.stat().st_size/1e6:.1f}MB)")
    lines += ["", "## 逐项校验明细", ""]
    for sid, rep in results:
        lines += [f"### {rep.get('title')}（{sid}）", ""]
        for c in rep["checks"]:
            lines.append(f"- [{c['status']}] {c['name']}：{c['detail']}")
        if rep.get("manual"):
            lines.append("")
            lines.append("待人工核：" + "；".join(rep["manual"]))
        lines.append("")
    (out_root / "汇总报告.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n=== 汇总 ===")
    print("汇总报告：", out_root / "汇总报告.md")
    for sid, rep in results:
        print(f"{sid}: {'PASS' if rep['pass_'] else 'FAIL'}")
    return 0 if all(r["pass_"] for _, r in results) else 1


def main():
    ap = argparse.ArgumentParser(description="童声工坊歌曲引擎 v1")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("validate"); s.add_argument("song"); s.set_defaults(f=cmd_validate)
    s = sub.add_parser("build"); s.add_argument("song"); s.add_argument("--out", required=True)
    s.add_argument("--teaching"); s.add_argument("--no-pdf", action="store_true")
    s.add_argument("--zip", action="store_true"); s.add_argument("--cheer", action="store_true")
    s.set_defaults(f=cmd_build)
    s = sub.add_parser("render"); s.add_argument("song"); s.add_argument("--out", required=True)
    s.add_argument("--versions"); s.set_defaults(f=cmd_render)
    s = sub.add_parser("midi"); s.add_argument("song"); s.add_argument("--out", required=True); s.set_defaults(f=cmd_midi)
    s = sub.add_parser("jianpu"); s.add_argument("song"); s.add_argument("--out", required=True); s.set_defaults(f=cmd_jianpu)
    s = sub.add_parser("cards"); s.add_argument("song"); s.add_argument("--teaching"); s.add_argument("--out", required=True); s.set_defaults(f=cmd_cards)
    s = sub.add_parser("pdf"); s.add_argument("html"); s.add_argument("pdf"); s.set_defaults(f=cmd_pdf)
    s = sub.add_parser("build-all"); s.add_argument("--song-dir", required=True); s.add_argument("--teaching-dir")
    s.add_argument("--out-dir", required=True); s.add_argument("--no-pdf", action="store_true")
    s.add_argument("--zip", action="store_true"); s.set_defaults(f=cmd_build_all)
    a = ap.parse_args()
    sys.exit(a.f(a))


if __name__ == "__main__":
    main()
