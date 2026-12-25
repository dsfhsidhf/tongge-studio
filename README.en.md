# tongge-studio

An open-source POC for a kindergarten song composer: a **rule-based engine** that turns a `song.json` into an age-appropriate song package — **numbered notation (jianpu), lyric card, teaching card, MIDI, WAV/m4a and a validation report**.

![Preview](screenshots/00-cover.png)

- 7 original songs (handwashing, nap lullaby, graduation, lining up, toy clean-up, quiet signal, goodbye) + one A/B arranger variant.
- 18–19 automated age-appropriateness checks per song (range, leaps, lyric counts, bars, structure, key, meter, BPM, sustained top notes…) and explicit human-review items (rhyme, abstract words, action safety, syncopation).
- Zero external dependencies beyond Python + numpy; all audio is synthesized by the project's own numpy synth; no CDN, no network.
- Optional DSH Agent preset: `tongge` / 「童声工坊 · 儿歌作曲官」.

## Quick start

Requires Python 3.9+ (tested on 3.12) and numpy.

```sh
git clone https://github.com/dsfhsidhf/tongge-studio.git
cd tongge-studio
python3 -m pip install -r requirements.txt
python3 engine/song_engine.py validate songs/xishou_xiaoban.json
python3 engine/song_engine.py build songs/shouwanju_xiaoban.json \
  --teaching "engine/机器可读/教学卡/shouwanju_xiaoban.json" \
  --out build/shouwanju_xiaoban --no-pdf
```

`--no-pdf` skips Chrome PDF generation. m4a conversion uses macOS `afconvert`; on other systems WAV is still produced. Set `CHROME_BIN` to point at Chrome/Chromium.

## Docs

- [docs/USAGE.md](docs/USAGE.md) — full command reference and workflow
- [docs/SONG_FORMAT.md](docs/SONG_FORMAT.md) — song.json format (v1.4)
- [docs/AGE_RULES.md](docs/AGE_RULES.md) — age-adaptation rule table (v1.5)
- [docs/OPTIMIZATIONS.md](docs/OPTIMIZATIONS.md) — 15 prioritized improvements with code evidence
- [docs/COMPLIANCE.md](docs/COMPLIANCE.md) — copyright, scope and privacy

## License

- Code, tools, technical docs: **MIT** (see [LICENSE](LICENSE)).
- Song content (`songs/`, `screenshots/`, `examples/`): original project's terms — free for kindergarten teaching and kindergarten activities; **no commercial redistribution/resale** (see [LICENSE-CONTENT.md](LICENSE-CONTENT.md)).

This is a POC, not legal advice, and not a production SaaS.
