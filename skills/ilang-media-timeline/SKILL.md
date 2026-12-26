---
name: ilang-media-timeline
description: Turn a brief or a reference video breakdown into an iLang video blueprint, render it into a sealed vertical clip with imt, record the owner's verdict in the owner's words, and evolve the next version by explicit key moves. Use when the user wants a short video, a set of variants of one video, or the next version of a clip they have judged.
license: MIT
---

# ilang-media-timeline (imt)

A blueprint is one iLang document. It says what the video is: the look (a `::STATE` preset with the media keys of SPEC-v4.1
§4.4), the spoken script with slot cues `@{hook}...@{/hook}`, the shots and overlays as `::LIST` tracks anchored to those
slots, one `[GEN:...]` line per take, and the judgment vector the author perceives for the act. Every cut, overlay window
and caption highlight is computed from the boundaries of the spoken words, so a new script or a new language reflows the
whole timeline. Every take and the cut leave their file with the request and the judgment inside (Media-Chain 1.2).

## Steps

1. Read the brief. Write the direction in one sentence before anything else (DNA-1): the most general aim the user gave.
2. `imt init <dir> --id <ID>` copies the demo blueprint; edit it. For a launch film or an explainer, read `vocabulary/LAUNCH-FILM-GRAMMAR.ilang.md` for the sequence and
   `vocabulary/SHOT-ARCHETYPES.ilang.md` for each shot; the 25 archetype cards in `templates/` take `template:<archetype_name>`. Keep every value inside the 20 media keys and the 29 core
   keys; never add a key. Presets hold what stays constant across versions; what will move goes on the GEN line.
3. `imt check <dir>/blueprint.ilang.md` until the canon validator reports 0 errors in strict mode and the checks report 0 findings.
4. `imt render <dir>/blueprint.ilang.md --series-id <ID>` makes series/<ID>/: the takes, `v1-cut.mp4`, `timeline_v1.json`,
   `<ID>.ilang.md` and runs the gate. Mode 0 needs no key: edge-tts, Playwright cards, FFmpeg. Without network the voice is
   a synthetic tone track, the record and the series document say so; never present it as speech. When the environment
   holds `TENCENTCLOUD_SECRET_ID`/`TENCENTCLOUD_SECRET_KEY` or `OPENAI_API_KEY`, `--tts auto` uses that vendor first
   (tencent, then openai) and the record names it; `--tts tencent|openai` asks for one and never falls back. Without c2patool the
   audio chains and the cut's chain are XMP sidecars and unsigned; say so when it matters. A `kind:image` or `kind:video`
   take is refused by `imt render` (Mode 1 providers are a library contract, not a CLI path yet).
5. `imt fanout ... --variants variants.json --series-id <ID>` renders each variant into its own series; unchanged takes come
   from the cache, the record shows cache_hits.
6. `imt inspect series/<ID>` reads every chain back byte for byte before you show anything.
7. Show the user the cut and one sentence. When they answer, `imt verdict series/<ID> --version v1 --status approved|rejected
   --why "<their words exactly as typed>"`. Never paraphrase, translate or shorten their words. Never change a verdict.
   The command refuses words that hold a double quote, a vertical bar or a line break (the DECIDE line cannot carry them):
   tell the user what was refused and ask them to retype; never alter the words yourself. `--status pending` with words
   is the user's "pending with a change"; it may be answered later, and the later answer is written after it, so no
   words of theirs are lost.
8. On a rejection, `imt evolve series/<ID>`: it starts from the blueprint the cut was rendered from, writes the lesson
   (dna3_lessons.jsonl), proposes `proposals/<ID>/v2.ilang.md` as explicit key moves and one sentence. The mode it prints
   is computed by f_v5 from the cut's vector. M3: show the sentence and wait for their go, then render it. M6: the proposal
   repeats a recorded logical error; the user decides, you do not retry it on your own. M5: the cut has no verdict yet.
   Pass `--blueprint` only with the file the cut was rendered from; a file with other GEN keys is refused. A render that
   fails before its document exists leaves nothing under series/ (the folder moves to `failed/<ID>/`); say what failed.
9. `imt gate series/<ID> --spec <ilang-spec checkout>` before anything is shared. Exit 0 or fix the engine, never the record.
10. End with the one line `S=0.00`, the action score f_v5 computes; the full JUDGE block when asked.

## Never

Expose a key or token (BYOK providers read `${ENV:NAME}` only). Hand-write an M line. Push, publish or post before the owner says so.
