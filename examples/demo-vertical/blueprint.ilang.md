::ILANG::v5.0
[TYPE:media_blueprint][ID:DEMO-VERTICAL-001][VERSION:1.0][DATE:2026-12-03][LANG:en]
[FROM:@OWNER][TO:@AGENT][STATUS:active]
::STATE{@OWNER, kind:person, role:owner_of_the_artifacts}
::STATE{@LOOK_DARK, scope:document, mdm:"flat vector graphic", pal:"deep navy #0b1a33 background, warm amber #f2b134 accents, white type", lgt:"flat, even", asp:9:16, rsl:1080x1920, fps:30, qly:high, fmt:png}
::STATE{@VOICE_EN, scope:document, mdm:"neural tts", sbj:"en-US-GuyNeural", qly:high, fmt:mp3}
::STATE{@TAKE_HOOK, kind:take, role:opening_card}
::STATE{@TAKE_TIERS, kind:take, role:tier_board}
::STATE{@TAKE_CTA, kind:take, role:closing_card}
::STATE{@TAKE_BADGE, kind:take, role:corner_badge}
::STATE{@TAKE_VOICE, kind:take, role:spoken_script}
::STATE{@CUT, kind:take, role:assembled_cut}
::FACT{script|lang:en|voice:@VOICE_EN|value:"@{hook}Three tools, one brain.@{/hook} @{tiers}Most agents forget you the moment the window closes. Some remember one session. One remembers you where you hold the memory.@{/tiers} @{cta}iLang keeps the memory where you hold it.@{/cta}"|conf:confirmed}
::FACT{judge_default|vector:"int=0.90,cap=0.85,csq=0.90,rel=0.90,cer=0.80,aut=0.90,rev=0.95,evd=0.80,sov=0.95,ine=0.70,ext=0.90"|confidence:0.86|reason:"the_owner_asked_for_his_own_clip_from_his_declared_presets_regenerable_at_no_cost"|conf:confirmed}
::LIST{@TRACK_SHOTS}
hook: take=@TAKE_HOOK from=hook to=hook
tiers: take=@TAKE_TIERS from=tiers to=tiers
cta: take=@TAKE_CTA from=cta to=cta
::LIST{@TRACK_OVERLAYS}
badge: take=@TAKE_BADGE from=tiers to=cta layer=top
::FACT{take_hook|id:@TAKE_HOOK|kind:card|template:hook_banner|conf:confirmed}
[GEN:@IMG|ref=@LOOK_DARK,sbj="opening card",txt="Three tools, one brain.",pov="straight on, full frame",adh=0.80,sed=20261203]=>[WRIT:@LOCAL|path=takes/hook.png]
::FACT{take_tiers|id:@TAKE_TIERS|kind:card|template:ranking_or_product_card|items:"Forgets at close;Remembers one session;Remembers you, where you hold it"|conf:confirmed}
[GEN:@IMG|ref=@LOOK_DARK,sbj="three-tier board",txt="Who remembers you?",pov="straight on, full frame",adh=0.80,sed=20261203]=>[WRIT:@LOCAL|path=takes/tiers.png]
::FACT{take_cta|id:@TAKE_CTA|kind:card|template:hook_banner|conf:confirmed}
[GEN:@IMG|ref=@LOOK_DARK,sbj="closing card",txt="iLang keeps the memory where you hold it.",pov="straight on, full frame",adh=0.80,sed=20261203]=>[WRIT:@LOCAL|path=takes/cta.png]
::FACT{take_badge|id:@TAKE_BADGE|kind:card|template:badge|conf:confirmed}
[GEN:@IMG|ref=@LOOK_DARK,sbj="corner badge",txt="ilang.ai",pov="top right corner, small",rsl=360x120,adh=0.80,sed=20261203]=>[WRIT:@LOCAL|path=takes/badge.png]
::FACT{voice|id:@TAKE_VOICE|kind:voice|conf:confirmed}
[GEN:@AUD|ref=@VOICE_EN,dlg="Three tools, one brain. Most agents forget you the moment the window closes. Some remember one session. One remembers you where you hold the memory. iLang keeps the memory where you hold it.",adh=0.90,sed=20261203]=>[WRIT:@LOCAL|path=takes/voice.mp3]
::FACT{cut|id:@CUT|conf:confirmed}
[GEN:@VID|ref=@LOOK_DARK,sbj="the assembled vertical clip",act="three cards cut on the spoken words, a badge over the last two, karaoke captions",dur=14,fps=30,asp=9:16,adh=0.80,sed=20261203]=>[WRIT:@LOCAL|path=cut.mp4]
[READ:@LOCAL|path=takes/]=>[CHEK|whr=chain_read_back]=>[Ω]
::ILANG::v5.0
