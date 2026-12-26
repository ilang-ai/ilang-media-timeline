# ilang-media-timeline

[![iLang in use](https://ilang.ai/api/pulse-badge)](https://ilang.ai/pulse/)

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24807369.svg)](https://doi.org/10.5281/zenodo.24807369)

Compiles a word-anchored iLang video blueprint into a reproducible vertical clip, and into 1-to-N variants, with every
take and the cut sealed under Media-Chain 1.2 and the next version proposed from the owner's own verdict.

- **The blueprint is iLang.** One `.ilang.md` that passes the canon grammar validator in strict mode: presets as `::STATE`
  with the 20 media keys of SPEC-v4.1, the spoken script with slot cues `@{hook}...@{/hook}`, shot and overlay tracks as
  `::LIST`, one `[GEN:...]` line per take, the perceived judgment vector. No key is added to the canon.
- **Cuts land on words.** The timeline is computed from the millisecond boundaries of the spoken words (edge-tts word
  boundaries in `imt render`; the library also aligns from a word sidecar or faster-whisper, not yet a CLI option), never
  typed in seconds. Change the script or the language and everything reflows.
- **Takes are cached by content.** `sha256(GEN request + resolved preset + provider + schema)`; a variant that changes one
  card reuses every other take and the record says how many.
- **Provenance in the file.** Each take and the cut carry their GEN line and `::JUDGE{v5.0}` block: an iTXt chunk in a PNG;
  for an audio take a C2PA assertion when c2patool is present, else an XMP sidecar bound to the file's sha256; the cut's
  chain is always its XMP sidecar, because a cut of takes is not a generator original (Media-Chain 1.2, MC-CX-001). The
  mode is computed by the frozen f_v5, never written by hand. The series document passes `tools/check_series.py`, the gate
  of the i-Lang/media-chain dataset. Without c2patool nothing is signed and the render says so.
- **The owner's words are the record.** `imt verdict` writes them as typed; a rejection yields a reading the next verdict
  settles; `imt evolve` proposes the next version as explicit key moves, keeps a one-sentence lesson per mistake
  (`dna3_lessons.jsonl`) and refuses, at M6, a proposal that repeats a logic already found wrong.

Clean room, MIT, Python 3.12+, standard library plus Pillow, edge-tts and Playwright; FFmpeg and ffprobe on the machine.

## Install

```
python -m venv .venv && .venv/Scripts/pip install -e ".[test]"   # or .venv/bin/pip on Linux
.venv/Scripts/python -m playwright install chromium
```

FFmpeg: `winget install Gyan.FFmpeg` (Windows) or your package manager. c2patool is optional (the XMP sidecar is the
fallback). A read-only checkout of [ilang-ai/ilang-spec](https://github.com/ilang-ai/ilang-spec) is the `--spec`
(or `IMT_SPEC`): the two validators and the gate read from it.

## Use

```
imt init my-clip --id MY-CLIP-001
imt check my-clip/blueprint.ilang.md
imt render my-clip/blueprint.ilang.md --series-id MY-CLIP-001
imt fanout my-clip/blueprint.ilang.md --variants my-clip/variants.json --series-id MY-CLIP-001
imt inspect series/MY-CLIP-001
imt verdict series/MY-CLIP-001 --version v1 --status rejected --why "Opening hook is too slow and caption contrast is weak"
imt evolve series/MY-CLIP-001                       # from the blueprint the cut was rendered from (--blueprint to override)
imt render proposals/MY-CLIP-001/v2.ilang.md --series-id MY-CLIP-001
imt gate series/MY-CLIP-001 --spec ../ilang-spec    # or: imt gate --spec ../ilang-spec --series series/MY-CLIP-001
imt sheet series/MY-CLIP-001                        # the contact sheet of the latest cut, under review/MY-CLIP-001/
```

`--tts auto|edge|synthetic` (auto falls back to a synthetic tone track, stores it under its own cache key and says so in
the record and in the series document), `--cards playwright|pillow` (a Playwright without its browser falls back to Pillow
and says so), `--json` before or after the command for the record. The demo in `examples/demo-vertical/` runs with no key
and no account. A verdict is refused, not altered, when the owner's words hold a double quote, a vertical bar or a line
break, because the DECIDE line cannot carry them: ask the owner to retype. A "pending with a change" answer stays on its
DECIDE line; the owner's later verdict is written as the next DECIDE line of the same version, never over it. A proposed
blueprint is written to `proposals/<ID>/vN.ilang.md`, beside `series/`, so the series folder keeps exactly one `.ilang.md`;
`imt evolve` refuses a `--blueprint` whose GEN keys are not the ones sealed in the cut, and never rewrites a proposal a
later cut was rendered from. A first render that fails before its document exists is moved to `failed/<ID>/` (its
`dna3_lessons.jsonl` keeps the lesson) so that `series/` holds only series the gate can read; two variants whose ids meet
in one folder once written in the series alphabet are refused before anything renders.

## BYOK providers (Mode 1)

A JSON manifest names external image, video or voice providers; headers take `${ENV:NAME}` and the key never leaves the
environment; the body is a template over the GEN keys; the response names the path of the artifact (base64 or URL).
See `providers.load_providers` and `providers.call_provider`. This is a library contract: `imt render` makes voice and
card takes only (Mode 0) and refuses a `kind:image` or `kind:video` take with a message before rendering anything; wiring
a manifest into the CLI is an open proposal. The core never depends on a vendor.

## Layout

`src/ilang_media_timeline/`: canon (f_v5 and the closed registries), blueprint, aligner, cache, providers, compositor,
chain, series, engine, cli; `templates/` the 28 HTML cards and `demo/demo-vertical/` the demo, both shipped inside the
package. `vocabulary/` the launch vocabulary (scene cards, archetypes, two books); `examples/cards-proof/` the two blueprints that render every card once. `examples/demo-vertical/` is the same demo for reading (a test keeps the two copies identical). `tools/check_series.py`
the dataset gate; `tools/acceptance.py` the book's A1-A9 run. `skills/ilang-media-timeline/SKILL.md` the agent skill.

## Canon

iLang is I Language, the native language of AI; in human terms, a protocol. Specification: [ilang-ai/ilang-spec](https://github.com/ilang-ai/ilang-spec).
Media Chain 1.2: [ilang.ai/media-chain](https://ilang.ai/media-chain/) (DOI 10.5281/zenodo.24269385). MIT.

## Install from the repository

```
pip install "git+https://github.com/ilang-ai/ilang-media-timeline@v0.4.0"
```

The dataset gate (`check_series.py`) ships inside the package, so an installed `imt` gates a series with only `--spec`
pointing at a folder that holds `ilang_grammar_validator.py` and `ilang_judge_validator.py` (an ilang-spec checkout, or the
`tools/` folder of the iLang DSH kit).

## Voices

`--tts auto` (the default) takes a vendor whose key is in the environment, then edge-tts, then the synthetic tone track;
every step down is written into the record and the series document. A named provider never falls back: its failure is
the error, in the vendor's words.

| `--tts` | needs | word times | voice in the blueprint (`sbj` of the voice preset) |
|---|---|---|---|
| `edge` | nothing | native (WordBoundary) | an edge-tts name such as `zh-CN-XiaoxiaoNeural`; another name takes the default for the language |
| `tencent` | `TENCENTCLOUD_SECRET_ID`, `TENCENTCLOUD_SECRET_KEY` | native (TextToVoice with EnableSubtitle, per character or word) | the VoiceType number, e.g. `101001`; another name takes 101001 (zh) or 101050 (en) |
| `openai` | `OPENAI_API_KEY` | whisper-1 (one transcription after gpt-4o-mini-tts, a second paid call) | an OpenAI voice name such as `alloy`; another name takes alloy |
| `synthetic` | nothing | computed | a tone burst per word, never presented as speech |

Keys are read from the environment and written nowhere; the record (`render_vN.json`) keeps `tts_mode`, `tts_voice`,
`tts_timing` and `tts_chars`, the series document's voice FACT keeps the mode and, when the times came from a
transcription, `timing:whisper-1`. `imt init <dir> --id <ID> --demo zh` starts from the Chinese demo; cards and captions
pick a CJK-capable font the platform ships (Microsoft YaHei, PingFang, Noto Sans CJK) and captions wrap by character.

## Facts, opening, respelling, contact sheet

Four things learned from watching how other book-to-film pipelines fail, written as rules the engine enforces (0.3.0), and a fifth from watching a poster kit truncate its own headlines (0.3.2):

- **RULE facts.** Every number, date or time the clip says or shows (the script, a card's `txt`, its `items`) needs a
  claim line in the blueprint: `::FACT{claim_<name>|says:"57.8%"|source:"<the primary record>"|locator:"<page, table or
  timestamp>"|conf:confirmed}`. `imt check` names each number without one, each claim without both a source and a
  locator, and each claim nothing says or shows any more; `imt render` refuses the blueprint until they pass. The
  claims are written into the series document under the cut (`::FACT{v1_claim_<name>|says:...|source:...|locator:...}`),
  so the record shows what was checked against what. A number is a token with ASCII digits; a numeral in words is a word.
- **RULE opening.** The first shot starts at the first cued slot (the first frame is the hook, not a lead-in), and the
  first word is spoken within one second of the start; a voice whose lead-in is longer is refused before any version is
  written, with the word and its time in the sentence. Both are in the record (`first_word_ms`).
- **Respelling.** `{{shown|spoken}}` in the script shows one form in the captions and says another to the voice
  (`{{iLang|i lang}}`, `{{2026|twenty twenty-six}}`); the pieces the voice speaks become one word in the timeline, from
  the first piece to the last, so a cut still lands on the word. The voice take's `dlg` is the spoken form; a proposal
  keeps the respelling as written.
- **Contact sheet.** `imt sheet <series> [--version vN] [--every 2000] [--out DIR]` extracts a frame at the start, every
  slot, every shot and overlay edge, every N ms and the end, and tiles them with the timecode, the slot and the word
  being spoken, into `review/<ID>/vN-sheet.png` beside the series root (never inside the series folder) with
  `vN-sheet.json` listing every frame. One look is enough for a verdict; the index is enough for a second model to
  report on the cut without playing it.
- **RULE visible (0.3.2).** Text the blueprint shows lands whole inside the safe area of the frame, the frame inset by
  six per cent of its shorter side, or the render is refused. A card whose title, items or badge text runs past the
  area, measured on the painted text in the browser or in Pillow, is refused before any PNG exists, and no fallback
  renderer draws it; a caption line that wraps past the bottom third the caption style declares, or holds a word wider
  than the usable width, is refused before any version is written, with the slot, the lines and the pixels in the
  sentence. Nothing is cropped, shrunk or cut short; the fix is shorter copy or a larger `rsl`. The record keeps how the
  captions were measured (`visible`: the font file or columns, the line height, the most lines a block took). The
  refusal is a lesson in `dna3_lessons.jsonl` like any failed render. The Pillow card wraps its item rows by columns as
  the HTML card does; the rule found the demo's third item painted to the frame's edge in that renderer.

Loudness is already one level across voices: the voice track passes `loudnorm` in the assembly, whichever vendor spoke it.

## Card templates and the launch vocabulary (0.4.0)

`templates/` holds 28 HTML cards. The first three (`hook_banner`, `ranking_or_product_card`, `badge`) are the ones the demo
uses; the other 25 are named after the shot archetypes below (`opening_beacon`, `stat_triad`, `split_verdict`, `closing_action`
and so on) and take the same placeholders: `txt`, `sbj`, `items` (as `item1` to `item6` or `items_html`), and the palette's
`bg`, `fg`, `accent`. A blueprint names one as `template:stat_triad` on the card's FACT line, as it named `template:hook_banner`;
RULE visible applies to every one of them. `examples/cards-proof/vertical/` and `examples/cards-proof/landscape/` are two
blueprints that render every template once at 1080x1920 and 1920x1080, with their render records and contact sheets.

`vocabulary/` is what the cards were made for:

- `scene-cards.csv`: 330 scenes of launch films and creator explainers, one row each: `purpose`, `beat`, `entry`, `exit`, the
  text and image slots, `duration_s`, `canvas`, `light_or_dark`, `theme_vars`, `signature_move`, and the measured
  `entry_ends_s` and `exit_holds_s`. For the 208 scenes that are HTML timelines the two windows were read from the live
  GSAP timeline in a headless browser, tween by tween, not from the source text; a tween that starts with the first frame
  and runs for at least max(3 s, 30% of the clip) is a camera drift, not an entry, and does not set the entry window.
- `archetypes.csv`: the 28 shot archetypes those scenes cluster into, with member counts, role in the sequence, duration
  range, canvas set, slot pattern and signature move. Twenty-five have a card template of the same name; `Host Split`,
  `Corner Picture` and `Cutout Stage` are footage layouts and have none.
- `SHOT-ARCHETYPES.ilang.md` and `LAUNCH-FILM-GRAMMAR.ilang.md`: two iLang engineering books (strict validator 0/0). The first
  gives each archetype as a step with its slots and timing; the second sequences a launch film or an explainer from them and
  refuses unsourced numbers (RULE facts still applies at render).

Clean room: the vocabulary says what the studied scenes do, in this engine's words; no text, asset or code of theirs is in
this repository.

## Citation

[CITATION.cff](CITATION.cff); Zenodo archives each release. Concept DOI [10.5281/zenodo.24807369](https://doi.org/10.5281/zenodo.24807369) (all versions); 0.1.0 is [10.5281/zenodo.24807370](https://doi.org/10.5281/zenodo.24807370); later versions are listed under the concept DOI.
