# YouTube channel toolkit for Claude: free skills, connectors and tools

Checked on 2026-12-03. Five research agents gathered the candidates. Then five more agents checked them: each one opened the vendor's pricing page, the GitHub repo or the official YouTube policy page, and tried to prove the "free" claim wrong.

**Free status labels used below:**
- **FREE**: open source, or a permanent $0 plan.
- **FREE TIER**: a permanent $0 plan, with the limits listed.
- **TRIAL**: free only for a short time, then paid.
- **PAID**: no $0 option.

---

## 0. Rules that decide whether you get paid (read first)

These come from YouTube's official help pages, checked 2026-12-03.

**Getting into the YouTube Partner Program (YPP), until Jan 31, 2027:**
- **Ad revenue:** 1,000 subscribers, plus either 4,000 public watch hours in the last 12 months or 10M Shorts views in the last 90 days. ([72851](https://support.google.com/youtube/answer/72851))
- **Lower tier (memberships, Super Chat, Shopping):** 500 subscribers, plus 3 public uploads in the last 90 days, plus either 3,000 watch hours or 3M Shorts views. ([13429240](https://support.google.com/youtube/answer/13429240))

**Changes for new applicants from Feb 1, 2027** (announced Aug 10, 2026):
- Ad revenue will need 8,000 watch hours in the last 365 days, or 20M Shorts views in the last 90 days.
- A channel earns from the Shorts Creator Pool only in months when it has at least 10M qualified Shorts views over 90 days.
- ([12843009](https://support.google.com/youtube/answer/12843009), [YouTube blog](https://blog.youtube/news-and-events/youtube-partner-program-updates-2027-new-opportunities-earn/))

**How Shorts pay:**
- Shorts ad money goes into a shared pool, and creators get 45% of their share.
- Music in a Short cuts your share of the pool: one track halves it, two tracks leave you a third. ([12504220](https://support.google.com/youtube/answer/12504220))

**"Inauthentic content": the rule that kills faceless AI channels.** It was renamed from "repetitious content" on Jul 15, 2025, and expanded in July 2026. These are **not** monetizable:
- templated or mass-produced videos
- "AI-generated content made with generic or unoriginal templates"
- slideshows or scrolling text with little narrative
- stitched-together unrelated AI clips
- repeated disturbing or shock themes
- AI "experts" giving health, legal or money advice

What **is** fine: AI used to edit your scripts, or to visualize a character or story *you* invented, as long as the final video shows your creative vision. ([1311392](https://support.google.com/youtube/answer/1311392))

**"Reused content":**
- Clipping or compiling other people's videos without significant commentary or changes is not monetizable.
- So is reading Reddit or news text aloud.
- This matters for any auto-clipper pointed at other creators. ([1311392](https://support.google.com/youtube/answer/1311392))

**AI disclosure:**
- Realistic synthetic content must be marked in YouTube Studio (Attributes > AI use).
- Since May 2026, YouTube can apply the label automatically. ([14328491](https://support.google.com/youtube/answer/14328491), [blog](https://blog.youtube/news-and-events/improving-ai-labels-viewers-creators/))

**Music:**
- A Short over 1 minute with any copyright claim is **blocked worldwide**. ([15424877](https://support.google.com/youtube/answer/15424877))
- Use the **YouTube Audio Library**: free, never claimed by Content ID, and OK for monetized videos. ([3376882](https://support.google.com/youtube/answer/3376882))

**Free AI voices and music are traps:**
- ElevenLabs Free: "cannot be used for any commercial purpose". ([source](https://elevenlabs.io/docs/help-center/legal/can-i-publish-the-content-i-generate-on-the-platform))
- Suno Free: non-commercial, and Suno keeps ownership of the songs. ([source](https://help.suno.com/en/articles/13614785))
- CapCut's built-in sounds and templates are non-commercial. ([source](https://www.capcut.com/clause/material-license-agreement?lang=en))
- **Kokoro-82M** (Apache-2.0) is a free voice you *can* monetize.

**Clickbait:**
- Titles or thumbnails that promise something the video doesn't deliver break the spam policy. ([2801973](https://support.google.com/youtube/answer/2801973))
- Swearing in a title or thumbnail limits ad earnings. ([6162278](https://support.google.com/youtube/answer/6162278))

---

## 1. Skills: the writing brain (hooks, story, emotion, retention)

All of these are free (MIT unless noted).

| Skill / plugin | What it gives you | Install |
|---|---|---|
| **Social Media Skills** (Frank Heijdenrijk; 106 skills, 480★) | `hook-writer` (first 3 s), `youtube-shorts` (Retention Ladder: Stop → Hold → Angle → Bridge), `youtube-long-form`, `storytelling-and-narrative`, `viral-reverse-engineering`, `short-form-video-script`, `thumbnail-design`, `youtube-publishing-and-metadata`, `analytics-and-reporting` | Anthropic Directory (card below), or `/plugin marketplace add social-media-skills/skills`. Note: its publishing skill routes to WoopSocial (free plan: 2 accounts, 30 credits/mo). Install only the skills you need, or all 106 crowd the context. |
| **Vyral content-skills** (340★) | `viral-short-form` (hook → escalation → payoff → CTA, plus drop-off critique), `viral-hooks` | `npx skills add vyralcontent/content-skills --skill viral-hooks`. The skills are free; the vendor also sells a paid product. |
| **claude-youtube** (AgriciDaniel, 934★, Beta) | 14 sub-skills: retention script with pattern interrupts every 60–90 s, 5 hook variants, SEO (3 titles, description, chapters), channel audit | `git clone` and copy into `~/.claude/skills`. Works on pasted data. Avoid its thumbnail generator (needs a paid Gemini key) and its yt-dlp transcript fetcher (YouTube ToS). |
| **screenwriting-skills** (jtydhr88, 2,255★) | 27 craft skills: Save the Cat beats, McKee scene/act structure, inciting incident, crisis → climax | `/plugin marketplace add jtydhr88/screenwriting-skills`. Skill text is in Chinese; it answers in your language. Heavy on context. |
| **Humanizer** | Strips the "AI voice" from scripts and captions | **Already installed** on your account |

**Craft sources to feed these skills** (free to read):
- **MrBeast production guide** (leaked, 2024): deliver the thumbnail's promise in minute 1 (that's where the most viewers leave), then build steadily, with a re-engagement beat around 3:00. ([text](https://www.alexanderjarvis.com/memo-how-to-succeed-in-mrbeast-production/))
- **Kallaway hook**: state the topic and why it matters to the viewer → "but" → a contrarian snapback. ([video](https://www.youtube.com/watch?v=nok9rnFQcb4))
- **"But / Therefore"** (Trey Parker & Matt Stone): link every beat with *but* or *therefore*, never "and then". This is where emotional build-up comes from. ([write-up](https://nofilmschool.com/2015/04/tony-zhou-storytelling-video-essay-f-fake-therefore-but-and-then))
- **Paddy Galloway Shorts study** (3.3B views, 2023): top Shorts keep 70–90% of viewers from swiping away; Shorts with average view duration over 50 s averaged 4.1M views. Directional only. ([thread](https://threadreaderapp.com/thread/1646898356419981315.html))
- **YouTube's title and thumbnail tips**: be accurate, put key words first, make the text readable at small size. ([12340300](https://support.google.com/youtube/answer/12340300))
- **Test & Compare**: built-in A/B test of up to 3 titles or thumbnails. The winner is picked by watch time, not click-through rate. Long-form only, not Shorts. ([16391400](https://support.google.com/youtube/answer/16391400))

---

## 2. Connectors: research, thumbnails, publishing, stats

| Connector | Status | What $0 gets you |
|---|---|---|
| **vidIQ** | FREE TIER | 150 credits/mo. Most research calls cost 5, so about 30 calls a month. Covers keyword research, outliers, trending, similar thumbnails, title ideas, and your channel's stats. MCP works on Free. ([pricing](https://vidiq.com/pricing/), [help](https://support.vidiq.com/en/articles/15082430)) |
| **TubeAlfred** (plugin + MCP) | FREE TIER | 50 credits/mo, no card. 1 credit per transcript or lookup; comments cost at least 5 credits per call. 15 skills, including competitor, sentiment, SEO audit and Shorts. Doesn't say where its YouTube data comes from. ([pricing](https://tubealfred.com/pricing.md)) |
| **Canva** | FREE TIER | The AI Connector works with a free Canva account; Brand Templates and Autofill are paid. The free AI allowance is small and its size isn't published. Canva's own docs disagree on whether Free is supported, so check after connecting. ([help](https://www.canva.com/help/mcp-agent-setup/)) |
| **Adobe for Claude** | FREE TIER | 109 tools, including Express designs, background removal, resizing, and turning horizontal video vertical for Shorts. Works with a free Adobe account or none. ([help](https://helpx.adobe.com/creative-cloud/apps/integration-with-other-apps/adobe-connectors/adobe-for-claude.html)) |
| **Buffer** | FREE TIER | 3 channels, 10 scheduled posts per channel (refills), 30 days of insights. Can publish YouTube Shorts. MCP included on Free. ([buffer.com/mcp](https://buffer.com/mcp)) |
| **Metricool** | FREE TIER | 1 brand, 20 scheduled posts/mo, 30 days of analytics, 5 competitors. MCP included on Free. ([help](https://help.metricool.com/mcp-limits-and-plan-requirements-h72jg)) |
| OpusClip | **already connected, TRIAL** | Your account: TRIAL plan, 90 min of credit. After the trial, the MCP needs Pro ($29/mo). The free web app exports with a watermark and expires files after 3 days. ([pricing](https://www.opus.pro/pricing)) |
| ElevenLabs | Free = non-commercial | Usable on a monetized channel only from Starter ($6/mo). |
| Descript | probably PAID for Claude | The API is "for all paying users". MCP on Free is not confirmed. |
| VideoDB, Eddie AI | TRIAL | One-time signup credits, then pay as you go. |
| Tella, Posty | TRIAL | 7 days. Posty requires a card. |
| Cardboard, Abracadabrax, ManyMotions, Creatify, Supermetrics | PAID / TRIAL | Skipped. ManyMotions horror Shorts are exactly the format the inauthentic-content rule demonetizes. |

---

## 3. Free tools on your PC that Claude Code can drive

| Tool | Job | Licence / status | Install |
|---|---|---|---|
| **FFmpeg** | cut, crop to 9:16, mix audio, burn in captions, encode | LGPL/GPL, FREE | `winget install ffmpeg` |
| **faster-whisper** / **WhisperX** | word-level timestamps for karaoke captions | MIT / BSD-2, FREE | `pip install faster-whisper` (WhisperX for tighter word alignment) |
| **auto-editor** | cuts silences into jump cuts, exports a timeline for Resolve, Shotcut or Premiere | Unlicense, FREE | GitHub release `.exe`; has its own agent skill: `npx skills add WyattBlue/auto-editor` |
| **Remotion** + official skills plugin | animated captions, text hooks and Short layouts written as code | Free for individuals and teams of up to 3, commercial use included | `claude plugin marketplace add remotion-dev/claude-code-plugin` |
| **HyperFrames** (HeyGen, Apache-2.0) | HTML → MP4; about 450 blocks for captions, kinetic text and transitions; 9 skills | FREE local render | `npx skills add heygen-com/hyperframes`. Avoid its `/reverse-any-video` (copies other videos). |
| **Kinocut** MCP | 208 FFmpeg tools, incl. one-call `video_shorts` | Apache-2.0, FREE | `claude mcp add kinocut -- uvx --from kinocut==2.2.0 kino --mcp` |
| **IT Reelsmaker** plugin | talking-head take → finished Short: removes pauses and retakes, virtual camera, designed hook scenes | MIT, local, FREE | Directory card below |
| **Herk Edit Kit** (3,354★) | 15 skills: cut silences and mistakes, `video-storytelling`, `short-form-edit` with hook and payoff planning | MIT, FREE (point it at local Whisper; its default transcription is paid ElevenLabs) | `git clone nateherkai/herk-edit-kit`; replace the bundled brand assets before publishing |
| **Kokoro-82M** | voiceover you can monetize | Apache-2.0, FREE | `pip install kokoro soundfile`, plus espeak-ng `.msi` |
| **ComfyUI + FLUX.1 [schnell]** | thumbnail backgrounds, B-roll stills | GPL + Apache-2.0, FREE if you have a decent GPU | Comfy Desktop; `comfyui-mcp` plugin for Claude |
| **ImageMagick** | scripted thumbnails: background + face cut-out + 3–5 words of bold text | free, commercial use allowed | imagemagick.org installer |
| **PySceneDetect** | finds shot cuts; pacing analysis | BSD-3, FREE | MSI from scenedetect.com |
| **OBS Studio** | recording; scriptable through its WebSocket | GPL-2, FREE | obsproject.com |
| **Shotcut** + shotcut-mcp | GUI editor that Claude can drive | FREE | `/plugin marketplace add matrodrigs/shotcut-mcp` |
| **yutu** MCP | official YouTube API: upload, titles and descriptions, thumbnails, captions, comments | Apache-2.0, FREE (Google API quota: 10,000 units/day, 100 uploads/day) | `winget install yutu`. Always set the privacy status: since Nov 2, 2026, uploads with no setting go **public**. |
| **youtube-studio-mcp** | your own analytics: retention curve, traffic sources, top Shorts, revenue | MIT, FREE (must sign in as the channel owner) | `pip install youtube-studio-mcp` |

**Left out on purpose:**
- **DaVinci Resolve Free.** Since version 21.1, scripting needs Studio ($295), so Claude can't drive the free edition.
- **CapCut.** No API, and its material library is non-commercial.
- **Piper voices.** Most of the popular ones (lessac, ryan) are research-only.
- **Downloaders: yt-dlp, transcript scrapers, Clips Kitty's link import.** YouTube's Terms forbid automated downloading. Use them only on your own videos.

---

## 4. A $0 pipeline that stays monetizable

1. **Idea:** vidIQ outliers and trending, TubeAlfred comment sentiment, `viral-reverse-engineering`. Study *why* a video works; don't copy it.
2. **Script:** `hook-writer` / `viral-hooks` → `storytelling-and-narrative` built on But/Therefore → retention beats → **Humanizer**. **Your own opinion, story or expertise goes in.** That is what keeps it clear of the inauthentic-content rule.
3. **Voice:** your own voice (best for monetization), or Kokoro.
4. **Edit:** auto-editor or IT Reelsmaker for cuts → faster-whisper word timings → Remotion or HyperFrames for captions and hook overlays → FFmpeg to encode. Music only from the YouTube Audio Library.
5. **Thumbnail and title:** Canva or Adobe (free), or ImageMagick plus FLUX. Then Test & Compare on long-form.
6. **Publish:** Buffer or Metricool (free), or yutu with privacy set explicitly. Tick **AI use** if anything looks realistically synthetic.
7. **Learn:** youtube-studio-mcp for retention and traffic. Check "viewed vs swiped away" by hand in YouTube Studio; the API doesn't expose it.
