::ILANG::v5.0::ENGINEERING_BOOK
[TYPE:engineering_book]
[ID:LAUNCH-FILM-GRAMMAR]
[VERSION:1.1]
[DATE:2026-12-26]
[LANG:en]

::STATE{@DIRECTOR, role:sequence_architect, builds:product_launch_films_and_creator_explainers}
::STATE{@BRAND_KIT, holds:product_name+one_line_pitch+three_to_five_real_features+sourced_numbers+logo_svg_or_png+primary_accent_hex+real_product_screenshots, rule:collected_from_real_product_before_scripting}
::STATE{@CANVAS_WIDE, scope:document, mdm:"clean geometric vector card", pal:"warm paper #f7f6f2 with slate #141820 ink and brand accent", lgt:"flat even", asp:16:9, rsl:1920x1080, fps:30, qly:high, fmt:png}
::STATE{@CANVAS_VERT, scope:document, mdm:"clean geometric vector card", pal:"obsidian #0b0e14 with crisp #f3f5f8 ink and brand accent", lgt:"flat even", asp:9:16, rsl:1080x1920, fps:30, qly:high, fmt:png}
::STATE{@CANVAS_SQUARE, scope:document, mdm:"clean geometric vector card", pal:"warm paper #f7f6f2 with slate #141820 ink and brand accent", lgt:"flat even", asp:1:1, rsl:1080x1080, fps:30, qly:high, fmt:png}

::FACT{two_grammars|conf:confirmed}
  T:A forty to ninety second product launch film persuades by moving cleanly from hook and concrete friction through live product proof to a single destination action.
  T:A fifteen to sixty second creator explainer teaches one mental model by alternating human presenter presence with synchronized diagrams charts and checklists.
  T:Both grammars anchor every visual cut to spoken script spans so re-recording or translating narration automatically reflows shot durations.

::OBJECTIVE{id:g1|owner:@DIRECTOR|trust:trusted|version:1|status:active}
  target: sequence either a forty to ninety second product launch film or a fifteen to sixty second creator explainer from the twenty-eight shot archetypes with zero fabricated claims
  ACCEPT: strict grammar validation passes with 0 errors and 0 warnings and generated blueprints pass imt check
  NON_GOALS: inventing customer quotes metrics or screenshots absent from BRAND_KIT
  DONE_WHEN: complete slot-cued blueprint and brand manifest are written and verified

::BOUNDARY{never:fabricate_user_counts_benchmarks_ testimonials_or_pricing_not_supplied_in_BRAND_KIT|scope:permanent}
::BOUNDARY{never:switch_between_light_and_dark_themes_mid_film_unless_a_Split_Verdict_explicitly_contrasts_two_panes_inside_one_palette|scope:permanent}
::BOUNDARY{never:crowd_more_than_one_idea_into_a_single_shot_beat_or_exceed_safe_area_margins|scope:permanent}

::RULE{brand_kit_first then inspect the real product site or repository first to populate BRAND_KIT with verbatim name pitch three to five features sourced figures logo primary accent and authentic screenshots; omit any slot whose real evidence is absent|source:canon}
::RULE{canvas_adaptation then choose 16:9 for desktop hero embeds and video platforms, 9:16 for mobile feeds and short-form vertical channels, and 1:1 for social feed cards; scale typography relative to short edge and keep eight percent horizontal and ten percent vertical safe margins|source:canon}
::RULE{surface_polarity then pick light paper polarity for editorial analytical B2B clarity or dark obsidian grid polarity for developer infrastructure CLI and cinema launches, locking one polarity across the entire cut|source:canon}
::RULE{prose_cadence_ranges then pace shots by spoken clause length and measured reading holds: opening settles finish within roughly half a second to one and a half seconds, crisp hooks and kinetic stamps span a short phrase of roughly three to six seconds, UI demos diagrams and charts span one to two full sentences of roughly six to twelve seconds, and every shot retains a steady terminal reading hold of roughly half a second to two seconds before the cut|source:canon}

::MODULE{LAUNCH_FILM|title:grammar for a forty to ninety second product launch film}
  [STEP] 1 Beat One Hook (typical span one short opening sentence; archetypes Opening Beacon or Kinetic Stamp): open with the product mark and sharp category thesis already visible on frame one so zero dead fade precedes the message.
  [STEP] 2 Beat Two Friction (typical span one to two sentences; archetypes Friction Ledger or Split Verdict): name the exact manual bottleneck or failure mode the audience recognizes without exaggeration.
  [STEP] 3 Beat Three Promise (typical span one declarative sentence; archetype Thesis Banner): state the core mechanism that eliminates the friction in ten words or fewer on screen.
  [STEP] 4 Beat Four Core Workflow Demo (typical span three to five sentences across two to four shots; archetypes Query Console then Checklist Cascade then Viewport Pullback or Cursor Walkthrough): demonstrate the primary product loop using real copy and authentic screenshots from BRAND_KIT.
  [STEP] 5 Beat Five System Clarity (typical span one to two sentences; archetypes Pipeline Relay Topology Graph or Mode Toggle): show how the product fits into the user stack or routes data deterministically.
  [STEP] 6 Beat Six Empirical Proof (typical span one to two sentences; archetypes Bar Race Odometer Metric Stat Triad or Matrix Scorecard): display only verified measurements backed by claim FACT lines; when no quantitative benchmark exists substitute Mosaic Showcase of real outputs.
  [STEP] 7 Beat Seven Social Verification (optional; typical span one sentence; archetype Endorsement Spotlight): include only when BRAND_KIT holds a real attributed remark; skip cleanly rather than inventing praise.
  [STEP] 8 Beat Eight Closing Action (typical span final sentence; archetype Closing Action): converge brand mark concrete verb and canonical URL on center grid with a persistent corner badge overlay spanning the final two beats.

::MODULE{CREATOR_EXPLAINER|title:grammar for a fifteen to sixty second creator explainer}
  [STEP] 1 Beat One Cold Thesis (typical span first spoken clause; archetypes Cutout Stage or Kinetic Stamp): open directly on the counter-intuitive claim or question with headline text visible on frame one.
  [STEP] 2 Beat Two Framing Split (typical span one to two sentences; archetype Host Split): anchor speaker on one rail while two or three concise bullets appear alongside each spoken point.
  [STEP] 3 Beat Three Section Reset (optional for clips above thirty seconds; typical span a two-word cue; archetypes Chapter Slate or Shutter Wipe): mark transitions cleanly when moving from diagnosis to mechanism.
  [STEP] 4 Beat Four Visual Mechanism (typical span two to three sentences; archetypes Pipeline Relay Topology Graph Layered Stack or Corner Picture over screen walkthrough): hand full visual stage to the diagram or live screen while narration drives step highlights.
  [STEP] 5 Beat Five Quantitative or Comparative Evidence (typical span one to two sentences; archetypes Bar Race Trend Trajectory Split Verdict or Delta Slider): contrast alternatives on a zero-anchored scale or before-and-after seam using sourced numbers only.
  [STEP] 6 Beat Six Actionable Takeaway (typical span final one to two sentences; archetypes Checklist Cascade or Closing Action): leave the viewer with a three-item action checklist or single resource pointer they can apply immediately.

::RUBRIC{G1: book opens and closes with canonical marker|check:count|path:media/LAUNCH-FILM-GRAMMAR.ilang.md|regex:"(?m)^::ILANG::v5\.0::ENGINEERING_BOOK$"|expect:2}
::RUBRIC{G2: strict grammar validator reports zero errors and zero warnings|check:cmd|run:"python tools/ilang-spec/ilang_grammar_validator.py --strict --lint media/LAUNCH-FILM-GRAMMAR.ilang.md"|expect:0}
::RUBRIC{G3: both launch film and creator explainer modules are specified|check:count|path:media/LAUNCH-FILM-GRAMMAR.ilang.md|regex:"(?m)^::MODULE\{(LAUNCH_FILM|CREATOR_EXPLAINER)\|"|expect:2}

::FALLBACK{no_quantitative_metrics_in_brand_kit then replace Beat Six data charts with Inspector Drawer or Mosaic Showcase of real capabilities|no_presenter_footage_for_explainer then substitute Thesis Banner and Checklist Cascade for Host Split and Cutout Stage so the explainer runs 100 percent typographically}

::PRIORITY{ owner_decision > BOUNDARY > RULE brand_kit_first > RULE safe_area_whole_text > OBJECTIVE > RUBRIC }
::ILANG::v5.0::ENGINEERING_BOOK
