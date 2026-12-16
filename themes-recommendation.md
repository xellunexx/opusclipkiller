# Final recommendation: two fully automated Shorts channels (2026-12-03)

**Labels:**
- [M] = measured today by a research agent or judge. I measured nothing new in this step.
- [S] = sourced (URL).
- [V] = vendor estimate.
- [C] = creator claim.
- [J] = judgment.
- [NM] = not measured.

YouTube help pages are cited by number: `support.google.com/youtube/answer/<number>`.

## 1. Chosen themes

### Channel A (new channel, Mode B): "What You're Actually Seeing"
This combines candidate #12 (the question-first pipeline) with #6 (the provenance badge and a long-form lane).

**Pitch:** each Short takes one real NASA, SVS or ESO clip that looks unreal and answers the one "wait, why?" question it raises, with real physics, in under a minute.

**A typical Short (35–55 s, never over 58.5 s):**
1. **0–1.5 s:** the strangest frame. A native 1080x1920 SVS file is used if one exists. Otherwise the 16:9 clip sits in a top window above a code-drawn info panel. A badge read from the metadata is burned in: CAMERA, DATA VISUALIZATION or ARTIST CONCEPT. The hook text is the viewer's question, 8 words or fewer.
2. **1.5–8 s:** the answer most people would guess, then "but".
3. **8–40 s:** the real mechanism in 3–5 cuts (another wavelength, a wider view, or a second cleared clip), with code-drawn scale discs, arrows and counters. One setback beat: "for decades scientists thought X…".
4. **40–52 s:** the payoff. The video returns to the opening frame with the answer drawn on it, so it loops. Then a hard end.

**On every Short:**
- The only voice is Kokoro. The original audio is removed and there is no music, so the Short keeps the full Creator Pool share [S 12504220].
- The credit is burned into the picture.
- Captions highlight each word as it is spoken.

**Example titles:**
- Why doesn't this loop on the Sun fall back down?
- It rains on the Sun. This is real telescope footage (only for clips badged CAMERA)
- The Moon wobbles every month and you never noticed
- Why the 2027 eclipse goes dark for over six minutes. Totality lasts up to 6 min 23 s near Luxor [S https://eclipse.gsfc.nasa.gov/SEgoogle/SEgoogle2001/SE2027Aug02Tgoogle.html].
- Why the Moon turns red during an eclipse

**Audience:**
- English-speaking adults aged 18–54 who are curious about science, written for US/UK/CA/AU viewers.
- Shorts pay per 1,000 views: US $0.328, UK $0.166, India $0.008 [V https://air.io/en/monetization/what-rpm-can-you-expect-from-shorts-in-2026].
- Framed for adults. Every upload sets selfDeclaredMadeForKids=false [S https://developers.google.com/youtube/v3/docs/videos].

**Why it can go viral:**
- "Is this real?" on beautiful pictures that need no language [J].
- Real footage stands out against AI space fakes. A fake "Avi Loeb" channel reached 1.4M views before it was removed [S https://futurism.com/artificial-intelligence/ai-fake-avi-loeb-youtube].
- Zack D. Films, a faceless science channel, was #9 in YouTube's 2025 US Top Creators [S https://www.tubefilter.com/2025/12/02/youtube-shorts-year-end-recap-mrbeast-squid-game-kpop-demon-hunters/].
- Dated hooks keep coming: the 2027 eclipse, Moon missions, and new SVS releases every week.

**Why it will not run out:**
- NASA library: 8,875 videos [M].
- SVS: 10,619 entries, 410 of them with native vertical files [M; the 410 was re-measured by a judge].
- ESO 4,411, ESA/Hubble 1,712 and ESA/Webb 298 videos [M].
- Each clip supports several different questions. At 1–2 Shorts a day this lasts decades [J]. The real limit is distinct questions, and the similarity gate enforces that.

**Footage sources and licences:**
- **NASA Image and Video Library API** (no key needed): NASA media are generally not copyrighted in the US. Rules: no NASA insignia, no implied endorsement, no likeness of current astronauts, and no "according to NASA" in AI-made products [S https://www.nasa.gov/nasa-brand-center/images-and-media/].
- **NASA SVS API** (no key needed): public domain unless noted. Some items carry licensed music that the API does not flag, so audio is always removed [S https://svs.gsfc.nasa.gov/help/; M on item 5338].
- **ESO, ESA/Hubble, ESA/Webb:** CC BY 4.0, commercial use allowed. The credit must be burned into the video. No identifiable people, no logos or music [S https://www.eso.org/public/copyright/, https://esawebb.org/copyright/]. Your rule allows CC BY only from vetted sources, so these need your approval once.
- **JPL:** a standing "any purpose" policy with the credit "Courtesy NASA/JPL-Caltech" [S https://www.jpl.nasa.gov/jpl-image-use-policy]. Phase 2 only (see section 2).
- **Overlays:** drawn by code with matplotlib/pycairo, already installed [M].
- **Excluded:**
  - esa.int material (no commercial use by default).
  - Records that name contractors or partners.
  - Crew close-ups.
  - NASA's own finished vertical explainers.
  - Any AI upscaling, which would require an AI disclosure [S 14328491].

**Honest risks:**
- **Reused content.** YouTube judges this across the whole channel, even when you have permission. "Content uploaded many times by other creators" is not allowed [S 1311392]. Mitigations:
  - The original layer (narration, overlays, cuts) must dominate. The design's 0.6 minimum share is labelled ADHOC and needs your approval.
  - Prefer less-reposted SVS and ESO items over famous clips.
- **False Content ID claims on public-domain footage.** They happen: NASA's own Curiosity landing video was taken down in 2012 [S https://boingboing.net/2012/08/06/curiosity-landing-removed-from.html]. The first claim pauses this channel automatically.
- **Misleading labels.** A visualization must never be called "real footage" [S 2801973].
- **Kids.** Space attracts children, and kids' audiences pay little per view [V].
- **Monetization bar.** From 2027-02-01, a new channel needs 20M qualified Shorts views in 90 days or 8,000 watch hours in 365 days [S https://blog.youtube/news-and-events/youtube-partner-program-updates-2027-new-opportunities-earn/]. Whether this channel reaches it is NM. A weekly long-form video is the realistic route.

### Channel B (old channel, original content): "The Price Tag"
This runs #9's evergreen money stories on #15's keyless government-data pipeline. Both judges arrived at this combination.

**Pitch:** each Short takes one everyday price (eggs, the penny, airline seats, the grocery dollar) and explains the real mechanism behind it, with charts animated from US government data. It never gives advice.

**A typical Short (35–55 s):**
1. **0–1.5 s:** a price counter jumps to the surprising number and the voice asks the question.
2. **1.5–8 s:** the obvious explanation, then "but".
3. **8–40 s:** a chart draws itself from BLS data with dated events marked. Then a second visual changes from video to video: a money-flow waterfall, a split receipt, a region map, a timeline or a scale comparison.
4. **40–50 s:** the twist: who actually keeps the money.
5. **50–55 s:** the payoff, then a hard end.

Story types rotate: myth-bust, follow-the-dollar, then-vs-now, two places compared, and one-number reveal. The credit "Data: U.S. Bureau of Labor Statistics" is burned in. No music.

**Example titles:**
- Eggs went from $1.20 to $6.23 a dozen. Then they crashed. BLS series APU0000708111: $1.203 in Jun 2019, $6.227 in Mar 2025 and $2.320 in Oct 2026 [M by #15; the Oct value was re-confirmed by a judge].
- Coffee costs more than double what it did in 2019. BLS: $4.053 → $9.249 [M by #15]. The cause is still to be sourced.
- Why airlines sell more seats than the plane has
- Why America stopped making pennies
- How much of your grocery dollar actually reaches a farmer? (Whether that data can be fetched without a key is NM.)

**Audience:**
- Everyday consumers aged 18–65, both genders, mostly in the US [J].
- It is the furthest from a space audience [J]. The actual overlap is NM; check it in Studio after launch.

**Why it can go viral:**
- Everyone pays these prices, so the "so that's why" moment gets shared and argued about [J].
- Advertisers pay more for finance topics [V]. One correction:
  - An agent quoted "finance $0.42 vs gaming $0.09" from fluxnote.
  - A judge fetched the page today and found Finance $0.08–0.35 and Gaming $0.02–0.08 [V https://fluxnote.io/guides/youtube-shorts-niche-selection-income-2026].
  - Finance still pays more, but the $0.42 figure is wrong.

**Why it will not run out:**
- BLS tracks 7,776 basic consumer-price indexes (243 items × 32 areas) [S https://www.bls.gov/cpi/additional-resources/cpi-item-aggregation.htm].
- New data comes out every month.
- Timeless pricing mechanisms (loss leaders, overbooking, prices ending in .99, shrinkflation) apply to thousands of products [J].

**Visuals and licences (all made by code, with no footage and no image model):**
- **BLS:** public domain; credit BLS. The API terms ask you to give the access date and to state that BLS cannot vouch for derived analyses. The BLS logo is a trademark [S https://www.bls.gov/opub/copyright-information.htm, https://www.bls.gov/developers/termsOfService.htm].
- **BLS API v1:** works without a key [M], up to 25 queries a day [S https://www.bls.gov/developers/api_faqs.htm].
- **Maps and icons:** Natural Earth is public domain [S https://www.naturalearthdata.com/about/terms-of-use/]. Material Symbols icons are Apache-2.0 [S https://github.com/google/material-design-icons].
- **Deferred:** EIA and Census now need keys (403 and a missing-key redirect [M]). Getting a key is a manual sign-up. FRED is avoided because some of its series belong to third parties [J].
- **No AI disclosure** is needed for charts [S 14328491].

**Honest risks:**
- **Sliding into advice or politics.** An AI persona giving financial guidance cannot be monetized [S 1311392]. Inflation and tariffs are politically charged and limit ads [S 6162278]. The gates that block this must stop the Short whenever they are unsure.
- **One wrong number destroys trust,** so the fact check is mandatory.
- **Charts may hold viewers less well than footage.** Retention is NM.
- **Template risk.** A monthly "this month's CPI" read-out would count as templated content or reading the news aloud [S 1311392].
- **Topics without sources.** Mechanism stories (popcorn margins, airline overbooking) need primary sources beyond BLS. If none is found, that Short is dropped.
- **The old channel's past.** It still holds 7 uncleared clips (5 unlisted, 2 private) [M]. Reviewers look at a channel's main theme and its recent videos [S 1311392]. Remove the clips and rebrand before relaunching.

## 2. Where the judges disagreed, and how I resolved it

| Issue | Judge 1 | Judge 2 | Resolution |
|---|---|---|---|
| Channel A pick | #12 | #6 "REAL, NOT AI" | Combine: #12's name and pipeline, plus #6's badge and long-form lane. I dropped "NOT AI" as the brand, for two reasons from Judge 1. A channel with an AI voice and AI-written scripts calling itself "Not AI" invites hypocrisy pile-ons. And its own ARTIST CONCEPT items contradict the name. A "real footage" hook is allowed only on clips badged CAMERA. |
| Channel B pick | #9 on #15's data | #15 with #9's story arcs | Same combination; the judges converged. |
| JPL policy | Verified | Page refused access (403) | JPL only in phase 2, after the pipeline stores a snapshot of the policy page and you approve it once. |
| fluxnote pay figures | Repeated the $0.42 figure | Fetched the page: different figures | Use the figures from the fetched page. |
| The "D5" step (you switch each video from private to public by hand) | Flagged it as breaking "nothing manual" | Same concern | Replace it with an automatic 24 h private holding period plus an API check. This is a design change that needs your yes. |

**Fatal flaws, kept and not overridden:**
- **#2 and #8 (archival film) are excluded** (Judge 1). Their rights cannot be checked automatically to the zero-strike standard: the Internet Archive does not vouch for rights status, and Getty sells the same films as stock footage [S https://help.archive.org/help/prelinger-archive/].
- **#14 (footage from research papers) is excluded** (Judge 2). Each paper has different authors who are not vetted, which breaks your CC BY rule. The download path was also not proven.

## 3. Runners-up

- **Channel A: #13 "Planet From Orbit"** (Earth seen from orbit: ice, dust, storms, lava; average score 6.29).
  - Weaknesses: it pulls toward disaster topics (6162278), many of the globe renders look alike, and the USGS download step is unproven.
- **Channel B: #16 "Why Is This Here?" map mysteries** (average 7.07), using #3's "true size" hooks.
  - Its data is clean: Natural Earth is public domain and Wikidata is CC0 [S https://www.wikidata.org/wiki/Wikidata:Licensing].
  - Weaknesses: global viewers pay less, the niche is crowded, borders are politically sensitive, and its audience overlaps space fans more than prices do [J]. It also needs pyproj installed.

## 4. What must be built or installed, and what is not measured

**Channel A, to build:**
- Download adapters for NASA, SVS and ESO. These use no YouTube download and no yt-dlp.
- The rights check and its record book from the Mode B design (steps B1–B4). Add JPL as its own source, and narrow the "courtesy" warning so it only rejects non-federal parties.
- A badge classifier (CAMERA / DATA VISUALIZATION / ARTIST CONCEPT).
- A moment finder (scene detection plus the qwen3-vl:4b vision model).
- An overlay renderer and the final FFmpeg render step.
- A research pack with at least 2 primary sources, a fact check, and a banned-phrase check.
- A similarity check against past scripts.
- An uploader that sets the made-for-kids and synthetic-media fields.
- A daily rights check that pauses the channel on any claim, and the automatic private holding period.
- **To install:** nothing mandatory; the renderers are already in C:\Python312 [M]. Pillow is missing from the creator-tools environment [M].

**Channel B, to build:**
- A BLS data fetcher and local store (25 queries a day or fewer).
- A story finder that spots unusual price moves, plus a list of mechanisms × products.
- A fact check: every number on screen must match the stored data.
- An advice and politics word filter.
- A chart-animation engine with 6–8 visual styles, a rule that rotates them, a similarity check, and the uploader.
- **To install:** nothing mandatory. Optional: pyproj/geopandas for maps, and Manim (MIT licence).

Neither channel needs an image or video generation model.

**Can it run with nothing done by hand?** Daily production, yes, once built [J]. These one-time owner steps cannot be automated:
1. Approve ESO, ESA/Hubble and ESA/Webb as sources (and JPL later).
2. Approve the ADHOC 0.6 original-layer minimum, and replacing the manual private-to-public switch with the automatic holding period.
3. Give an explicit yes to deleting or privatizing the old channel's 7 clips.
4. When the channels qualify: accept the Partner Program terms and link AdSense. These are contracts only the owner can sign.

Only on exception: a claim or strike notice. The factory pauses itself and waits.

Unclear: uploads from an API project that Google has not verified may stay locked to private until Google audits the project.

**Not measured:**
- Views, retention, and pay per 1,000 views for each theme.
- Audience overlap between the two channels.
- Render time per Short.
- How well Kokoro pronounces astronomy names.
- Whether Studio's copyright-check results can be read through the API.
- How often public-domain footage gets false claims.
- How crowded each niche is.
- Whether either channel reaches the 2027 thresholds.

## 5. Scores
Each number is the mean of 7 criteria scored 0–10 by each judge. This is arithmetic on the judges' scores, so it is judgment, not measurement.

| # | Channel | Theme | Judge 1 | Judge 2 | Average | Status |
|---|---|---|---|---|---|---|
| 9 | B | Hidden economics of prices | 7.00 | 7.43 | 7.21 | Chosen (combined) |
| 15 | B | Price Tag, BLS with no key | 6.86 | 7.43 | 7.14 | Chosen (combined) |
| 6 | A | REAL, NOT AI | 6.71 | 7.43 | 7.07 | Chosen (combined) |
| 16 | B | Why Is This Here? (maps) | 6.86 | 7.29 | 7.07 | Runner-up |
| 3 | B | Your Map Is Lying | 6.57 | 7.43 | 7.00 | |
| 10 | B | Why It's There (maps) | 6.71 | 7.29 | 7.00 | |
| 12 | A | What You're Actually Seeing | 6.86 | 7.00 | 6.93 | Chosen (combined) |
| 0 | A | Real, Not CGI | 6.00 | 7.14 | 6.57 | Same idea as #6 |
| 4 | B | Hidden Price (company filings) | 6.14 | 6.86 | 6.50 | |
| 13 | A | Planet From Orbit | 6.14 | 6.43 | 6.29 | Runner-up |
| 1 | A | Built to Break | 5.43 | 6.14 | 5.79 | |
| 14 | A | Slow-Mo Science | 5.43 | 5.71 | 5.57 | Fatal flaw (Judge 2) |
| 8 | A | Tomorrow, As Promised | 4.14 | 4.43 | 4.29 | Fatal flaw (Judge 1) |
| 2 | A | Time Machine Footage | 3.86 | 4.57 | 4.21 | Fatal flaw (Judge 1) |

**In plain words:**
- **The goal:** two channels that the factory fills by itself, that people want to watch, that pay, and that never get a copyright strike.
- **The pick:**
  - The new channel (Mode B) explains real NASA and ESO space clips, one viewer question per Short.
  - The old channel explains why everyday things cost what they cost, using charts drawn by code from US government data.
- **Why these two:** they draw different people. Both have years of topics. Neither uses anyone's footage without clearance. Both judges ranked these two theme families at or near the top.
- **What you would have to do:** nothing day to day. You make four one-time decisions (approve the sources, approve the thresholds, say yes to removing the 7 old clips, and later sign the Partner Program and AdSense terms).
- **Proof:** the data sources, licences and the 2027 rules were checked today by the agents and judges. Views, audience overlap and earnings have not been measured.