::ILANG::v5.0::ENGINEERING_BOOK
[TYPE:engineering_book]
[ID:SHOT-ARCHETYPES]
[VERSION:1.1]
[DATE:2026-12-26]
[LANG:en]

::STATE{@AUTHOR, role:clean_room_motion_architect, scope:twenty_eight_reusable_video_shot_archetypes}
::STATE{@AGENT, role:video_blueprint_author, uses:imt_and_local_HTML_card_templates, never:invents_unsourced_numbers_or_mixes_palettes}
::STATE{@LOOK_PAPER, scope:document, mdm:"clean geometric vector card", pal:"warm paper #f7f6f2 ground with slate #141820 ink and cobalt #2458eb accent", lgt:"flat even studio illumination", asp:16:9, rsl:1920x1080, fps:30, qly:high, fmt:png}
::STATE{@LOOK_OBSIDIAN, scope:document, mdm:"clean geometric vector card", pal:"obsidian #0b0e14 grid ground with crisp #f3f5f8 ink and amber #f0b429 accent", lgt:"flat even studio illumination", asp:9:16, rsl:1080x1920, fps:30, qly:high, fmt:png}

::FACT{corpus_basis|count:330|archetypes:28|roles:13|conf:confirmed}
  T:Three hundred thirty motion scenes collapse cleanly into twenty-eight orthogonal shot archetypes without losing communicative role.
  T:Every join and overlay window anchors to named spans of the spoken script via slot cues rather than fragile hard-coded timestamps.

::OBJECTIVE{id:g1|owner:@AUTHOR|trust:trusted|version:1|status:active}
  target: select and instantiate any of the twenty-eight shot archetypes into a valid imt blueprint using only the twenty media profile keys and twenty-nine core keys
  ACCEPT: strict validator reports 0 errors and 0 warnings and imt check passes with 0 findings
  NON_GOALS: adding new media keys or writing cut points in raw seconds
  DONE_WHEN: every shot in the target blueprint maps to an archetype below and passes safe-area and fact checks

::BOUNDARY{never:place_cut_points_in_seconds_inside_a_track_always_anchor_from_and_to_on_spoken_script_slot_cues|scope:permanent}
::BOUNDARY{never:state_a_metric_date_or_price_without_a_matching_claim_FACT_naming_source_and_locator|scope:permanent}
::BOUNDARY{never:let_rendered_type_cross_outside_the_safe_area_or_clip_at_frame_edges|scope:permanent}
::BOUNDARY{never:mix_multiple_colour_themes_within_one_assembled_film|scope:permanent}

::RULE{first_frame_is_hook then the very first frame of the opening shot displays the hook headline already legible so a scrolling viewer reads the premise before frame two|source:canon}
::RULE{every_number_has_source then every digit token spoken in dlg or printed in txt carries a claim FACT with source and locator|source:canon}
::RULE{safe_area_whole_text then all text stays whole inside an eight percent horizontal and ten percent vertical safe margin on landscape square and vertical canvases alike|source:canon}
::RULE{single_film_palette then every take in one blueprint points ref at the same document LOOK preset so background ink and accent stay locked end to end|source:canon}

::MODULE{ARCHETYPES|title:catalog of twenty-eight shot archetypes}
  [STEP] 1 Opening Beacon (6 scenes; role opening; template opening_beacon; slots sbj and txt alone): use on the first spoken clause to pair brand emblem and category thesis; viewer learns who speaks and what problem space owns the clip; move locks beacon ring emblem and headline onto center grid; track line `hook: take=@TAKE_HOOK from=hook to=hook`
  [GEN:@IMG|ref=@LOOK_OBSIDIAN,sbj="brand emblem lockup",txt="Headline thesis",pov="straight on, full frame",adh=0.85]=>[WRIT:@LOCAL|path=takes/01.png]
  [STEP] 2 Friction Ledger (2 scenes; role pain; template friction_ledger; slots sbj txt plus 2-4 semicolon items): use right after the hook to expose manual workflow waste; viewer sees legacy steps stack and dim under an accent strike bar; move staggers numbered pain rows from items meta; track line `pain: take=@TAKE_PAIN from=pain to=pain`
  [GEN:@IMG|ref=@LOOK_OBSIDIAN,sbj="legacy bottleneck list",txt="Manual handoffs stall releases",pov="straight on, full frame",adh=0.85]=>[WRIT:@LOCAL|path=takes/02.png]
  [STEP] 3 Thesis Banner (7 scenes; role promise; template thesis_banner; slots sbj and txt alone): use at the pivot from pain to solution; viewer absorbs one bold declarative sentence; move unfurls display type beneath a crisp accent rule; track line `promise: take=@TAKE_PROMISE from=promise to=promise`
  [GEN:@IMG|ref=@LOOK_OBSIDIAN,sbj="core value declaration",txt="One local record settles every mismatch",pov="straight on, full frame",adh=0.85]=>[WRIT:@LOCAL|path=takes/03.png]
  [STEP] 4 Query Console (32 scenes; role demo; template query_console; slots sbj txt plus item1 typed command): use when showing a user typing an instruction command or search; viewer sees plain input trigger automated execution; move reveals item1 inside an input shell beside the RUN pill; track line `query: take=@TAKE_QUERY from=query to=query`
  [GEN:@IMG|ref=@LOOK_OBSIDIAN,sbj="command input bar",txt="Replay yesterday checkout trace",pov="close up, centered panel",adh=0.85]=>[WRIT:@LOCAL|path=takes/04.png]
  [STEP] 5 Checklist Cascade (7 scenes; role demo; template checklist_cascade; slots sbj txt plus 3-5 semicolon items): use for multi-stage automated verification or onboarding steps; viewer watches sequential tasks complete in order; move illuminates item rows top to bottom with vector checkmarks; track line `steps: take=@TAKE_STEPS from=steps to=steps`
  [GEN:@IMG|ref=@LOOK_OBSIDIAN,sbj="automated task checklist",txt="Contract verification complete",pov="straight on, centered card",adh=0.85]=>[WRIT:@LOCAL|path=takes/05.png]
  [STEP] 6 Viewport Pullback (28 scenes; role demo; template viewport_pullback; slots sbj and txt alone): use to connect a micro control action to the full application workspace; viewer sees local activity inside surrounding window chrome; move reframes from tight widget crop to full window shell; track line `workspace: take=@TAKE_VIEW from=workspace to=workspace`
  [GEN:@IMG|ref=@LOOK_PAPER,sbj="application window frame",txt="Live workspace overview",pov="medium wide, straight on",adh=0.85]=>[WRIT:@LOCAL|path=takes/06.png]
  [STEP] 7 Cursor Walkthrough (21 scenes; role demo; template cursor_walkthrough; slots sbj and txt alone): use when teaching a concrete click path; viewer learns the exact button that activates a result; move glides vector pointer arrow onto target pill; track line `click: take=@TAKE_CLICK from=click to=click`
  [GEN:@IMG|ref=@LOOK_PAPER,sbj="interactive button focus",txt="Approve clean snapshot",pov="close up, control focus",adh=0.85]=>[WRIT:@LOCAL|path=takes/07.png]
  [STEP] 8 Mode Toggle (6 scenes; role demo; template mode_toggle; slots sbj txt plus 2-3 semicolon items with optional 0-100 trailing integer): use when contrasting two live operating modes such as draft versus strict; viewer sees dependent parameters scale when a switch flips; move highlights active mode pill and scales meter track; track line `toggle: take=@TAKE_TOGGLE from=toggle to=toggle`
  [GEN:@IMG|ref=@LOOK_OBSIDIAN,sbj="segmented mode switch",txt="Strict offline verification active",pov="close up, centered control",adh=0.85]=>[WRIT:@LOCAL|path=takes/08.png]
  [STEP] 9 Inspector Drawer (22 scenes; role demo; template inspector_drawer; slots sbj txt plus 2-4 semicolon items): use to expose structured metadata fields and audit pills cleanly; viewer reads real parameters without tiny screen clutter; move populates two-column monospace property slots; track line `inspect: take=@TAKE_INSPECT from=inspect to=inspect`
  [GEN:@IMG|ref=@LOOK_OBSIDIAN,sbj="structured property inspector",txt="Schema fields verified",pov="straight on, centered panel",adh=0.85]=>[WRIT:@LOCAL|path=takes/09.png]
  [STEP] 10 Pipeline Relay (15 scenes; role diagram; template pipeline_relay; slots sbj txt plus 3 semicolon stage items): use to explain how input data moves across stages to output; viewer grasps end-to-end causality and stage order; move numbers and links three stage boxes left to right; track line `flow: take=@TAKE_FLOW from=flow to=flow`
  [GEN:@IMG|ref=@LOOK_OBSIDIAN,sbj="three-stage pipeline diagram",txt="Capture then verify then seal",pov="straight on, full frame",adh=0.85]=>[WRIT:@LOCAL|path=takes/10.png]
  [STEP] 11 Topology Graph (20 scenes; role diagram; template topology_graph; slots sbj txt plus 4 semicolon hub-and-spoke items): use to show one hub engine serving multiple client tools or channels; viewer grasps ecosystem breadth at one glance; move anchors item1 as core hub above item2 to item4 spokes; track line `hub: take=@TAKE_HUB from=hub to=hub`
  [GEN:@IMG|ref=@LOOK_OBSIDIAN,sbj="hub and spoke architecture",txt="One core across every runtime",pov="straight on, full frame",adh=0.85]=>[WRIT:@LOCAL|path=takes/11.png]
  [STEP] 12 Layered Stack (2 scenes; role diagram; template layered_stack; slots sbj txt plus 3-4 semicolon tier items): use when separating storage judgment and surface responsibilities; viewer sees clear architectural boundaries; move stacks horizontal strata with accent left bars; track line `layers: take=@TAKE_LAYERS from=layers to=layers`
  [GEN:@IMG|ref=@LOOK_OBSIDIAN,sbj="three-tier system stack",txt="Protocol above transport",pov="straight on, centered stack",adh=0.85]=>[WRIT:@LOCAL|path=takes/12.png]
  [STEP] 13 Odometer Metric (5 scenes; role data; template odometer_metric; slots sbj and txt alone): use when one sourced number proves the claim; viewer locks onto a single large tabular figure and its unit caption; move frames txt as a high-contrast monospace readout; track line `metric: take=@TAKE_METRIC from=metric to=metric`
  [GEN:@IMG|ref=@LOOK_OBSIDIAN,sbj="single primary readout",txt="0 external network calls",pov="straight on, full frame",adh=0.85]=>[WRIT:@LOCAL|path=takes/13.png]
  [STEP] 14 Bar Race (5 scenes; role chart; template bar_race; slots sbj txt plus 2-4 semicolon items with trailing 0-100 integer): use to compare measured magnitude across two to four options; viewer sees the proportional gap anchored at zero; move sizes each horizontal bar fill from the item trailing integer; track line `bars: take=@TAKE_BARS from=bars to=bars`
  [GEN:@IMG|ref=@LOOK_OBSIDIAN,sbj="horizontal benchmark bars",txt="Latency cut to twelve milliseconds",pov="straight on, full frame",adh=0.85]=>[WRIT:@LOCAL|path=takes/14.png]
  [STEP] 15 Trend Trajectory (5 scenes; role chart; template trend_trajectory; slots sbj txt plus 3 semicolon milestone items with trailing 0-100 integer): use to show directional progress across measured intervals; viewer reads slope and milestone inflection; move plots SVG polyline coordinates from item trailing integers; track line `trend: take=@TAKE_TREND from=trend to=trend`
  [GEN:@IMG|ref=@LOOK_PAPER,sbj="calibrated line chart",txt="Steady throughput across builds",pov="straight on, full frame",adh=0.85]=>[WRIT:@LOCAL|path=takes/15.png]
  [STEP] 16 Stat Triad (21 scenes; role proof; template stat_triad; slots sbj txt plus 3 colon-separated value:label items): use to group three complementary proof numbers on one screen; viewer scans speed accuracy and cost together; move splits each item into a large accent figure above its caption; track line `triad: take=@TAKE_TRIAD from=triad to=triad`
  [GEN:@IMG|ref=@LOOK_OBSIDIAN,sbj="three-column metric board",txt="Verified benchmark summary",pov="straight on, full frame",adh=0.85]=>[WRIT:@LOCAL|path=takes/16.png]
  [STEP] 17 Split Verdict (22 scenes; role proof; template split_verdict; slots sbj txt plus 2-4 semicolon items with trailing 0-100 integer): use for direct old-way versus new-way contrast; viewer sees why the featured column wins; move pairs dual columns and scales comparison bars from trailing integers; track line `verdict: take=@TAKE_VERDICT from=verdict to=verdict`
  [GEN:@IMG|ref=@LOOK_OBSIDIAN,sbj="two-column workflow contrast",txt="Guesswork versus deterministic replay",pov="straight on, full frame",adh=0.85]=>[WRIT:@LOCAL|path=takes/17.png]
  [STEP] 18 Matrix Scorecard (1 scene; role proof; template matrix_scorecard; slots sbj txt plus 3-5 semicolon items via items_html): use when auditing candidate tools against strict criteria; viewer checks numbered compliance rows; move populates ordered numeral badges and criterion lines; track line `matrix: take=@TAKE_MATRIX from=matrix to=matrix`
  [GEN:@IMG|ref=@LOOK_PAPER,sbj="criteria audit table",txt="Full compliance across checks",pov="straight on, full frame",adh=0.85]=>[WRIT:@LOCAL|path=takes/18.png]
  [STEP] 19 Delta Slider (3 scenes; role proof; template delta_slider; slots sbj txt plus 2 semicolon items with trailing 0-100 integer): use when visual or code transformation is best shown in place; viewer sees raw state become clean output across a divider; move sets split stage and scales progress meter from trailing integer; track line `delta: take=@TAKE_DELTA from=delta to=delta`
  [GEN:@IMG|ref=@LOOK_OBSIDIAN,sbj="before and after split stage",txt="Raw trace to clean report",pov="straight on, full frame",adh=0.85]=>[WRIT:@LOCAL|path=takes/19.png]
  [STEP] 20 Mosaic Showcase (30 scenes; role demo; template mosaic_showcase; slots sbj txt plus 3-6 semicolon tile items): use to demonstrate breadth of templates deliverables or presets; viewer senses catalog variety while reading the highlighted tile; move populates three-column bento grid and accents item2; track line `mosaic: take=@TAKE_MOSAIC from=mosaic to=mosaic`
  [GEN:@IMG|ref=@LOOK_OBSIDIAN,sbj="multi-tile output grid",txt="Ready across every stack",pov="wide shot, straight on",adh=0.85]=>[WRIT:@LOCAL|path=takes/20.png]
  [STEP] 21 Endorsement Spotlight (1 scene; role social; template endorsement_spotlight; slots sbj txt plus 2 attribution items): use when presenting one real attributed customer or auditor quote; viewer reads verbatim testimony and speaker role; move sets italic quote txt above item1 author and item2 role; track line `quote: take=@TAKE_QUOTE from=quote to=quote`
  [GEN:@IMG|ref=@LOOK_PAPER,sbj="attributed editorial quote",txt="Cut release debugging in half",pov="straight on, centered card",adh=0.85]=>[WRIT:@LOCAL|path=takes/21.png]
  [STEP] 22 Kinetic Stamp (7 scenes; role type; template kinetic_stamp; slots sbj and txt alone): use to punctuate a short spoken thesis of three to six words; viewer locks onto rhythmic high-weight typography; move centers uppercase poster type over an accent rule; track line `stamp: take=@TAKE_STAMP from=stamp to=stamp`
  [GEN:@IMG|ref=@LOOK_OBSIDIAN,sbj="high-impact typographic beat",txt="Local first. Zero drift.",pov="straight on, full frame",adh=0.85]=>[WRIT:@LOCAL|path=takes/22.png]
  [STEP] 23 Chapter Slate (7 scenes; role transition; template chapter_slate; slots sbj and txt alone): use at structural boundaries inside longer explainers; viewer resets attention for the next numbered section; move frames kicker and chapter title beside a vertical accent bar; track line `chapter: take=@TAKE_CHAPTER from=chapter to=chapter`
  [GEN:@IMG|ref=@LOOK_PAPER,sbj="numbered section divider",txt="Part Two: Deterministic Verification",pov="straight on, full frame",adh=0.85]=>[WRIT:@LOCAL|path=takes/23.png]
  [STEP] 24 Shutter Wipe (2 scenes; role transition; template shutter_wipe; slots sbj and txt alone): use for rapid momentum handoff between contrasting segments; viewer experiences crisp visual punctuation without jump cut; move fills stage card in solid accent ink with inverted type; track line `wipe: take=@TAKE_WIPE from=wipe to=wipe`
  [GEN:@IMG|ref=@LOOK_OBSIDIAN,sbj="directional transition plane",txt="Next",pov="straight on, full frame",adh=0.85]=>[WRIT:@LOCAL|path=takes/24.png]
  [STEP] 25 Host Split (13 scenes; role presenter; template checklist_cascade; slots sbj txt plus 2-4 semicolon items and 1 speaker_clip): use in creator explainers where speaker eye contact and structured notes carry equal weight; viewer watches presenter on one rail while points update beside them; move pairs fifty-percent speaker frame with staggered evidence rail; track line `host: take=@TAKE_HOST from=host to=host`
  [GEN:@VID|ref=@LOOK_PAPER,sbj="speaker rail beside evidence list",act="explaining three verification steps",txt="Three checks before shipping",pov="medium shot, split frame",adh=0.85]=>[WRIT:@LOCAL|path=takes/25.mp4]
  [STEP] 26 Corner Picture (4 scenes; role presenter; template viewport_pullback; slots sbj and txt plus 2 video_layers): use during dense software or chart walkthroughs where full-canvas legibility comes first; viewer follows main screen with compact speaker commentary in safe corner; move docks rounded speaker badge in corner over full stage; track line `pip: take=@TAKE_PIP from=demo to=proof layer=top`
  [GEN:@VID|ref=@LOOK_OBSIDIAN,sbj="corner narrator window",act="narrating live walkthrough",pov="close up, corner frame",rsl=360x360,adh=0.85]=>[WRIT:@LOCAL|path=takes/26.mp4]
  [STEP] 27 Cutout Stage (8 scenes; role presenter; template thesis_banner; slots sbj and txt plus 1 alpha_speaker): use for high-craft editorial openers where speaker stands in front of large wall typography; viewer perceives physical depth between human narrator and thesis board; move layers alpha-matted presenter foregrounded over typographic card; track line `cutout: take=@TAKE_CUTOUT from=hook to=promise`
  [GEN:@VID|ref=@LOOK_PAPER,sbj="foreground speaker over wall typography",act="addressing camera directly",txt="Why most benchmarks drift",pov="medium shot, eye level",adh=0.85]=>[WRIT:@LOCAL|path=takes/27.mp4]
  [STEP] 28 Closing Action (28 scenes; role cta; template closing_action; slots sbj and txt alone): use on the final spoken sentence to leave one unmistakable action and destination address; viewer knows exactly where to go when the clip ends; move converges kicker headline and vector launch pill at center stage; track line `cta: take=@TAKE_CTA from=cta to=cta`
  [GEN:@IMG|ref=@LOOK_OBSIDIAN,sbj="closing destination lockup",txt="Run Keelwatch locally today",pov="straight on, full frame",adh=0.85]=>[WRIT:@LOCAL|path=takes/28.png]

::RUBRIC{A1: book opens and closes with the canonical marker|check:count|path:media/SHOT-ARCHETYPES.ilang.md|regex:"(?m)^::ILANG::v5\.0::ENGINEERING_BOOK$"|expect:2}
::RUBRIC{A2: strict grammar validator reports zero errors and zero warnings|check:cmd|run:"python tools/ilang-spec/ilang_grammar_validator.py --strict --lint media/SHOT-ARCHETYPES.ilang.md"|expect:0}
::RUBRIC{A3: all twenty-eight archetypes are present as numbered steps|check:count|path:media/SHOT-ARCHETYPES.ilang.md|regex:"(?m)^\s*\[STEP\]\s+[0-9]+"|expect:28}

::FALLBACK{video_provider_unavailable then render card-based equivalents in Mode 0 through imt templates and record the substitution|missing_claim_source then omit the numeric figure and express the comparison qualitatively rather than inventing a citation}

::PRIORITY{ owner_decision > BOUNDARY > RULE first_frame_is_hook > RULE every_number_has_source > OBJECTIVE > RUBRIC }
::ILANG::v5.0::ENGINEERING_BOOK
