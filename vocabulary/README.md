# vocabulary

The launch vocabulary of ilang-media-timeline 0.4.0: what 330 scenes of launch films and creator explainers do, written in
this engine's words, and the two books that sequence them.

| File | What it is |
|---|---|
| `scene-cards.csv` | 330 rows, one per scene: `own_name`, `source_ref`, `family` (`launch` HTML timelines or `creator` script scenes), `category`, `purpose`, `beat`, `entry`, `exit`, `text_slots`, `image_slots`, `duration_s`, `canvas`, `light_or_dark`, `theme_vars`, `signature_move`, `entry_ends_s`, `exit_holds_s`. |
| `archetypes.csv` | 28 shot archetypes: `own_name`, `members`, `role`, `typical_duration_range`, `canvas_set`, `slot_pattern`, `signature_move`. Member counts sum to 330. |
| `SHOT-ARCHETYPES.ilang.md` | iLang engineering book: each archetype as a numbered step with its slots, timing and the card template of the same name. |
| `LAUNCH-FILM-GRAMMAR.ilang.md` | iLang engineering book: how a launch film (16:9, 9:16, 1:1) or a creator explainer is sequenced from the archetypes; numbers need a source. |

How the windows were measured. For the 208 `launch` scenes the timeline is an HTML file with a GSAP timeline. Each file was
opened once in a headless Chromium and the tweens were read from the live timeline object (absolute start, duration, repeat,
target, properties). `entry_ends_s` is the end of the opening group (the tweens that start within 0.32 s of the first visible
one), clamped to [0.22 s, 45% of the clip]; a tween that starts with the first frame and runs for at least max(3 s, 30% of the
clip) is a camera drift, not an entry, and is left out of that group. `exit_holds_s` is the time from the last visible tween's
end to the end of the clip, at least 0.08 s. The 122 `creator` scenes emit their tween positions as literal numbers, read as
written. Full-clip ambient loops (at least 90% of the clip) set neither window.

Using it with imt: pick the sequence from LAUNCH-FILM-GRAMMAR, write each shot as a card take whose FACT line names
`template:<archetype_name>` (for example `template:stat_triad`), give it `items` and a `txt`, and let `imt check` and `imt render`
enforce RULE facts and RULE visible as for any blueprint. The three archetypes without a card (`Host Split`, `Corner Picture`,
`Cutout Stage`) are footage layouts; they describe how real footage is framed, and a blueprint uses them with image takes.

Clean room. The scenes were studied, not copied: no text, asset, source line or asset path of theirs is in this folder, and
`source_ref` is an opaque study id. The vocabulary carries the engine's MIT licence.
