# Shorts experiment v1: two automated channels

**Status:** approved in advance by the operator on 2026-12-03 ("одобрявам … шипвай"). This is an experiment. It is built in stages, and every stage is tested and logged in `creator-tools\CHANGELOG.md`.
**Supersedes for now:**
- the APEX factory's YouTube lane, which is stopped (its task is disabled, see the factory CHANGELOG);
- the parked designs: A1 rev2 (two-channel split inside the factory) and the surgical Mode B addendum.

Their safety ideas are carried over below. Their code changes are not made.

## Operator decisions this design rests on
1. **New channel = Mode B:** edited, narrated Shorts built only from rights-cleared footage.
2. **Old channel = the second theme:** original content (chosen by the theme research).
3. **No manual work.** The only steps left to the operator cannot be automated:
   - one Google sign-in for the new channel;
   - the Cloud Console "In production" switch, so the sign-in does not expire every 7 days;
   - the YPP/AdSense signup, later.
4. **Upload private, check after a soak, then publish automatically.** A hazard halts that channel.
5. **The published voice is Kokoro only.** The original audio of any footage is never used.
6. **Zero-strike posture:**
   - allowlisted sources only;
   - a per-asset rights record;
   - deny cues;
   - auto-halt on any hazard.

## Shape
```
brain (scheduled Claude run, one per channel per day)
   │ writes script.json (researched facts with URLs)
   ▼
studio CLI (deterministic; every gate lives here, not in the prompt)
   topic → footage (rights gate) → voice (Kokoro) → assemble (FFmpeg) → QC gate → publish private (channel guard) → sweep (soak check → public | halt)
   ▲
ledger.sqlite (topics, assets + rights evidence, renders, uploads, channel pins, halts)
```
- **Code:** `<user-home>\creator-tools\studio\` (Python package, run with the creator-tools `.venv`).
- **Command:** `bin\studio.cmd`.
- **Data:** `<user-home>\creator-tools\studio_data\` (ledger, footage cache, renders).
- **Secrets** stay in DPAPI vaults under `%LOCALAPPDATA%\clippipe\`, and no code prints them:
  - the old channel reuses the existing factory vault `auth\`, which holds its token;
  - the new channel gets `auth_modeb\`, with the new OAuth client JSON from Downloads.

## Gates (fail closed)
| Gate | Rule |
|---|---|
| **Channel binding** | Each channel has a pinned channel id in the ledger. Pins are written only by `studio bind`:<br>• Old channel: `channels.list(mine)` must equal the `snippet.channelId` of the 7 legacy uploads (one `videos.list`).<br>• New channel: consent is run in the browser; `channels.list(mine)` must differ from the old pin.<br>• Before every write: `channels.list(mine)` must equal the pin.<br>• After insert: the response `snippet.channelId` must equal the pin.<br>A mismatch latches that channel's halt. |
| **Rights (Mode B)** | Footage comes only from allowlisted APIs; v1 has the NASA Image and Video Library (`images-api.nasa.gov`), U.S. government work, 17 USC 105.<br>A per-asset record stores the nasa_id, center, photographer and secondary_creator, the metadata sha256, the asset URL and the fetch time.<br>An asset is refused on deny cues in the title, description or keywords: ©, copyright, courtesy of a non-NASA party, partner or company names (SpaceX, Boeing, Blue Origin, ESA, JAXA, Roscosmos, Getty, AP, Reuters), logo or insignia, astronaut portrait or interview.<br>An asset with no NASA center is refused. |
| **Audio** | The footage is decoded with `-an`. The final audio comes only from the Kokoro WAV, plus a cleared music bed later. QC checks that there is exactly one audio stream, and the render receipt lists its audio inputs. |
| **Script** | Required fields: hook, beats, payoff, title and description.<br>Every fact carries a source URL.<br>The estimated narration is 30–55 s.<br>An endorsement lexicon is refused ("NASA endorses", "official NASA", "NASA-approved", "in partnership with NASA").<br>A topic already used on that channel is refused. |
| **QC** | 1080x1920, 30 fps, duration ≤ 59 s, captions burned, loudness about −14 LUFS, no black stretch longer than 1 s. |
| **Upload** | • A per-channel daily cap (1).<br>• The upload row is claimed in the ledger (UPLOADING) inside `BEGIN IMMEDIATE` before any API call.<br>• The bytes' sha256 must equal the QC'd render.<br>• Privacy is always private.<br>• The description carries the credits and a no-endorsement line. |
| **Sweep** | Once `soak_hours` (6) have passed: `videos.list status,contentDetails`. The video goes public only if all hold: processed, no rejectionReason, no regionRestriction, still private. Anything else keeps it private and latches the channel halt. Only the operator's word clears a halt (`studio resume`). |

## Stages
| Stage | Build | Gate (before → after) |
|---|---|---|
| **S1** | NASA source adapter with rights gate; script validator; Kokoro voice; assembler; QC. | Unit tests for the gates. One Mode B Short rendered end to end from a hand-written script: before, nothing; after, an MP4 passing QC, with a receipt listing assets, audio inputs and hashes. Checked by probe and by looking at frames. |
| **S2** | Vault (DPAPI, compatible with the factory's files); `studio bind`; publisher (guard, claim, upload private, post-check). | Old channel pinned from the legacy uploads (2 units). New channel: the operator signs in once and it is pinned. One private test upload to the new channel, read back private with the right channelId. Negative test: the guard refuses a wrong pin with 0 inserts. |
| **S3** | Sweep. | A dry-run on the test upload, then a real flip to public only if it is clean. Hazard fixtures halt the channel. |
| **S4** | Scheduler: the daily brain run per channel. | One full unattended run produces one private upload per channel. |
| **S5** | Generator for the old channel's theme (format from the research). | Same gates. |

## Not in v1 (stated, not hidden)
- **Music.** It comes later: the YouTube Audio Library needs one signed-in download, and ACE-Step (Apache-2.0) is not installed or measured.
- **Claim detection.** Content ID claims on a non-partner channel have no API field; that is an inference, not measured.
- **Monetization.** Whether YouTube will monetize a fully automated channel is not measured; the inauthentic-content risk is accepted for the experiment.
- **The exposed API key.** The key pasted in chat is not used by this design (OAuth only; NASA needs no key) and should be deleted in Cloud Console.
