# Sky hound: new ideas from the SDSS archive (design)

Approved by the operator on 2026-12-18 ("да, напиши хрътката"), as described in chat.

## Why

The operator's working theory: viewers leave at 3–8 s because they recognise the video. The voice, topic and order
are the same as in hundreds of other Shorts, and the shots are synthetic or familiar. The channel's end goal is to
learn how the feed's staged sieve works and to make every Short pass it. New ideas taken from real data, with real
pictures, are one lever on that.

Today's hound (`studio/hound.py`) reads 24 news feeds and asks "what is new". SDSS is not news. It is an archive of
real objects with real images, so the sky hound asks "what is strange in real data".

## Goals

- Propose topic cards for real SDSS objects. Each card carries:
  - why the object is strange;
  - its numbers from the archive;
  - a real SDSS image;
  - a page that talks about it.
- Cards go into the same reserve as the news hound's cards (`hound_store`), with `kind: "sky"`. The operator picks.

## Non-goals

- No rendering, no contest, no script writing. The hound only proposes.
- No footage source for SDSS images in this step. Cards carry the picture for the operator to look at. Using it in a
  render is a later step.

## Anti-goals

- **A card that presents a pipeline error as a discovery.** Measured on 2026-12-18: the archive's "most distant
  quasars" (`SpecObj`, `class='QSO'`, `zWarning=0`, S/N > 5) all read z ≈ 7.0, and several sit together near
  ra 86°, dec −8°. The known SDSS quasars stop near z 6.4, so the extremes of a raw query are mostly fitting errors.

## The truth rule

- Numbers come from the SQL row, never from the model.
- A card is `verified` only when a page on an allowed domain names the object and states the claim. That page must
  pass `sources.find_quote`, the same check every script fact goes through.
- A card without that page is still kept, marked "unconfirmed", with advice, like the news hound's unverified
  cards. Nothing is dropped for taste.

## How it works

1. **Queries.** `studio/sky_queries.yaml` is a list the operator can edit. Each entry has:
   - `id`;
   - the story question (for example "how fast can a star leave the galaxy?");
   - the SQL;
   - `top` (rows to keep).
   Queries run through the SkyServer web service:
   `https://skyserver.sdss.org/dr18/SkyServerWS/SearchTools/SqlSearch?format=json&cmd=...`
2. **Images.** Each row gets a cutout from
   `.../SkyServerWS/ImgCutout/getjpeg?ra=&dec=&scale=&width=&height=`, stored under `studio_data/sky_hound/`.
   - Credit: "Sloan Digital Sky Survey (SDSS), CC BY 4.0, sdss.org". Policy:
     https://www.sdss.org/collaboration/image-use-policy/ (checked 2026-12-18).
3. **The model.** The same runner as the news hound writes `topic`, `angle`, `first_line` and `scale`. It works from
   the row, the query's question and the confirming page, if there is one. The card fields match the news hound's
   card.
4. **Run.** It runs as `studio sky-hound`, and from the board in the existing hound slot (one model job at a time).
5. **Config.**
   - `sdss.org` is added to mode_b `source_domains` as "Sloan Digital Sky Survey".
   - SkyServer is reached only through those two URL shapes.

## Left to the builder

- The first set of queries (about 6). Wording and SQL are the builder's call, and are listed in the CHANGELOG.
- The cutout size and scale.
- How a confirming page is found. Start with the object's name from SkyServer, then the allowed domains. No page
  found means "unconfirmed".
