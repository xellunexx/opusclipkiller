# Packaging: title, thumbnail, emoji on screen, music with a mood

Operator, 2026-12-18, after studying Professor Of Universe, COSMIC CODE and Beyond Earth:

> "I'm trying to extract the recipe, not the content. Nothing similar or stupid. We don't change the template. We keep
> this length, with voice. We aim for the best, cool, original, provocative and authentic script. We steal nothing."

## Intent

Our Shorts tell the truth, but the wrapping (title, picture, sound) does not promise an experience before the viewer
decides whether to stay. Every one of our 7 videos stopped between 665 and 1,316 views. The channels we studied wrap a
single true fact in a mood: a dark ambient track, a title that is an unsolved riddle, coloured key words and emojis.
This change sharpens the wrapping. The content stays ours.

## Goals

1. **Title:**
   - provokes curiosity every time;
   - short, familiar words, a little slang;
   - 1–2 emojis;
   - no dashes.
2. **Thumbnail:** every upload gets its own thumbnail, made from our own hook frame.
3. **Emoji on screen:** emojis may appear in the on-screen text (hook text, labels), drawn in colour.
4. **Music:** the music carries the mood of the story (mystery, threat, wonder). It is heard in the first second and in
   the pauses. The voice stays clear over it.

## Non-goals

- The template stays: 65–74 s, voiced, our ladder and footage renderers.
- No silent Shorts, no meme dialogue, no copying of another channel's lines, chains or format.
- No trending commercial sounds through the API.

## Anti-goals: it fails even if it works when

- A title or thumbnail promises something the video does not show. The truth gate still applies to the title.
- The music masks the voice: speech must stay intelligible, as measured today on the stems.
- An emoji is spoken by the voice, or drawn as an empty box.
- A title rule blocks a render. Title style is taste: it only advises ([[creative-choices-not-gated]]).

## Measured facts this design rests on

- `Script` accepts emojis and dashes in `title` (tried "bro the Sun is HUGE 💀": accepted). A full `studio check` with
  such a title: not measured.
- The writer prompt (`studio/writer.py` ~606–637) has no rules for the title at all.
- `publish.lint_title` only warns about stop words, ALL CAPS and "vague" words. Its vague list includes `insane` and
  `crazy`, which are slang the operator now wants.
- Upload: `youtube.py` `videos().insert`. No thumbnail is made or sent anywhere.
- The OAuth scope is `youtube.force-ssl`, which `thumbnails.set` accepts. Whether YouTube shows a custom thumbnail
  for a Short, and whether this channel is allowed custom thumbnails: not measured.
- On-screen text:
  - the ladder renderer draws in Chrome (`studio/hf/film/scene.js`), which has colour emoji fonts on Windows;
  - burned captions and badges use libass/ffmpeg with Arial (`assemble.py`), which has no emoji glyphs.
  - Not measured in either.
- Music: `audio.select_track(ch.music_mood, seed=topic)` picks one of 4 `cosmic` beds. The library has 1 `mystery` and
  1 `focus` bed; all are our own synthesized CC0 pack. `BED_DB = -8.5` with a sidechain duck. QC measures the bed
  under the voice and in pauses on the stems.

## Approaches considered

| Part | Chosen | Others and why not |
|---|---|---|
| Title | Writer rules + `lint_title` advice | A blocking title gate: refused, because taste is not gated |
| Thumbnail | Our own hook frame + title text, rendered by the same Chrome the ladder uses, sent with `thumbnails.set` after the upload | Pillow drawing: emoji colour support is uncertain. Hand-made in Studio: not repeatable |
| Emoji on screen | Allowed where Chrome draws; refused in spoken lines and in libass-drawn text | Stripping emojis silently: hides the problem |
| Music | A `music_mood` per script, chosen by the writer, plus a lift of the bed in the first second and in pauses | One louder bed for all: one mood for every story. Trending sounds: no API, no licence |

## Design

### 1. Title

- **Writer prompt** gets a TITLE block:
  - curiosity first: an unsolved or surprising promise the video keeps;
  - at most about 8 words, short familiar words;
  - a little slang is fine;
  - 1–2 emojis, at the end or replacing a word;
  - no dashes;
  - nothing the video does not show.
- **`lint_title` advice** (warnings only, shown in `check` as today):
  - `dash` for an em dash, an en dash or a spaced hyphen;
  - `no_emoji` and `too_many_emoji` (more than 2);
  - `long_words` for words over 10 letters that are not names in the fact bank. Builder's call how names are
    recognised.
- **Slang:** `insane` and `crazy` leave the vague list. The rest stay.

### 2. Thumbnail

- `studio render` writes `thumbnail.jpg` (1080×1920, under 2 MB) into the render folder:
  - the hook frame (`craft_frame0.jpg` already exists) as the picture;
  - the title text large on top, with its emojis.
- It is drawn by the Chrome path, so emojis come out in colour.
- `studio publish` calls `thumbnails.set` after `videos.insert` succeeds.
  - A refusal (not allowed for Shorts, channel not verified, any HTTP error) is logged in the ledger and in the publish
    output. The upload stands.
  - The units are logged like `videos.insert`.
- Rename-without-render ([[rename-without-render]]): a title change does not re-render. A thumbnail for a new title
  is made from the existing render folder by a separate command (`studio thumbnail --render <id>`), with no re-render.

### 3. Emoji on screen

- Allowed in `hook_text` and in ladder labels (drawn by Chrome).
- `check` refuses:
  - an emoji in a spoken beat line. It is fit, not taste: the voice would read it or skip it. Fix: move it to
    `hook_text` or a label.
  - an emoji in text that libass draws (footage path captions), until that path has an emoji font. Fix: same.

### 4. Music with a mood

- A new optional script field, `music_mood`: `cosmic`, `mystery`, `tension` or `wonder`.
  - The writer chooses it for the story. When missing, the channel's mood applies, as today.
  - A mood with no track in the library falls back to the channel mood, with advice, not a refusal.
- **The lift:** the bed is louder in the first ~1.5 s, before the first word, and in pauses longer than ~0.6 s. Under
  the voice it ducks as today.
- **QC keeps measuring on the stems.** The speech-to-bed margin under the voice must not fall below today's floor.
  Builder: read the current QC threshold and keep it.
- **Tracks:**
  - Real music comes only from the YouTube Audio Library, downloaded by the operator, then added to
    `music_library.yaml` with licence and SHA-256 (the existing allowlist).
  - Until then, the synthesized pack gets `tension` and `wonder` beds built by `studio audio-pack --build`.
  - Who supplies tracks is the operator's call.

## Tests the builder adds (each seen failing first)

- `lint_title`:
  - warns on "Earth vs the Sun — who wins" (`dash`);
  - warns on a title with no emoji;
  - does not warn on "crazy".
- `check` refuses a beat line holding "💀" and accepts the same emoji in `hook_text`.
- A Chrome-drawn frame with "💀" in the hook text has coloured pixels in the emoji's box (not grey, not empty).
- `thumbnail.jpg` exists after a render: 1080×1920, under 2 MB.
- `publish` with a fake API that refuses `thumbnails.set` still records the upload, and logs the refusal.
- The mix with a lift:
  - the bed measures louder in the first second and in a pause than under the voice;
  - the speech margin under the voice is unchanged.

## Left to the builder

- How names are told from long words in `lint_title`.
- The thumbnail layout (text size, position, shadow), within: title readable at phone-grid size, nothing over the
  bottom 20% (YouTube's overlay).
- The exact lift level and fade times, within the QC speech floor.

## Open questions for the operator

1. Who supplies real music: you download tracks from the YouTube Audio Library, or we stay with the synthesized pack
   for now?
2. The first upload with a thumbnail tells us whether YouTube takes custom thumbnails for our Shorts. Is it fine to
   try it on one of the private videos already uploaded (for example Titan, jo-WZQNwq8Y)?
