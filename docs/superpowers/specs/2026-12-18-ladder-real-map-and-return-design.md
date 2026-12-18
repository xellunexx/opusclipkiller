# Ladder v2: a real galaxy map and a way home (short design, 2026-12-18)

## Why
The operator watched render 5 of the Planck → Sloan Great Wall Short and raised two problems:
- the ending ("And the ladder does not end") connects to nothing;
- the wall is drawn from made-up dots.

The operator agreed to three points (2026-12-18):
1. **A true map.** The wall is drawn from a real survey map, not over the 2MRS sky map. 2MRS shows directions on the
   sky, not depth, so the wall drawn over it would sit where it is not.
2. **YOU ARE HERE.** It becomes the turning point of the story, not decoration.
3. **A way home.** The end goes back down to Planck, so the Short closes in a loop on its hook.

## Goals
- **The wall moment shows real galaxy positions.** The source is the SDSS spectroscopic galaxies in the equatorial
  slice where the wall was found (Gott et al. 2005, ApJ 624:463, arXiv astro-ph/0310571).
  - The slice is −2° < dec < 2°.
  - Each galaxy is drawn by right ascension (angle) and redshift (distance).
  - The tag reads "SDSS DATA: EACH DOT A REAL GALAXY", not "ILLUSTRATION".
- **We sit at the apex.** In a slice map we are the apex of the wedge, so the map is anchored with its apex on YOU ARE
  HERE, at the ladder's true scale.
- **The wall's own galaxies light up** where the paper places the wall. The region is the right-ascension and distance
  window from the paper, checked against its figure before it is coded.
- **The way home.** After the wall, the camera returns to YOU ARE HERE on a spoken word. Then it descends through the
  plane to the first frame (Planck) over the last sentence, so the loop lands on the hook.
- **A new payoff text, numbers free.** For example: "Somewhere on that map, one dot is us. Inside it, one star, one
  world, and atoms. And under the atoms, the floor."

## Non-goals
- No 2MRS sky map.
- No third-party picture of a galaxy with "you are here".
- No new numbers in the script. The wall stays quoted from NASA: nearly 1.5 billion light years long, about one billion
  light years away.

## Anti-goals
- **A wall drawn where it is not.** That would be a fail even if it looks good.
- **Old ladders change.** That would also be a fail. Ladders without the new field keep the 0.5 s snap back, and the
  tests pin the shipped scripts as identical.
- **A descent that flashes.** QC flash ≤ 3/s is still binding.

## Constraints
- **Data.**
  - SDSS public data is in the public domain (sdss.org image-use policy, read 2026-12-18). The description credits
    SDSS anyway.
  - skyserver.sdss.org forbids automated fetching (robots.txt `Disallow: /`). The operator runs the query in a
    browser and saves the CSV. The agent only reads the file, as untrusted data, in its own folder, with `python -I`.
- **Query** (SDSS DR17, SkyServer SQL search, CSV output):
  `SELECT ra, dec, z FROM SpecObj WHERE class = 'GALAXY' AND zWarning = 0 AND dec BETWEEN -2 AND 2 AND z BETWEEN 0.001 AND 0.15`
- **Distance.** The distance from z is d = c·z / H0 with H0 = 70 km/s/Mpc. That is accurate enough below z = 0.15
  (about 8 %), and the frame says "distances approximate".
- **Stored data.** The stored file is a reduced copy (angle and distance rounded, about 1 MB), so the repo carries no
  raw dump.

## Approaches
- **A. Real SDSS slice, anchored at YOU ARE HERE (chosen).** It is true, it shows the wall the way it was found, and
  "you are here" is the wedge apex by construction. Cost: the operator downloads once.
- **B. Draw the wall over the 2MRS sky map.** Rejected. It is an angular projection: the wall would be drawn where it
  is not.
- **C. Keep the made-up dots, better styled.** Rejected. The operator asked for the real map, and the made-up dots
  must stay labelled ILLUSTRATION.

## How it is built (the builder's frame)
- **The map data.** `studio/ladder.py` gains a loader for the reduced map file. The `map` op takes real points when the
  file is there.
  - The Laniakea moment shows the inner part of the same map, around the apex. Without the file, the map stays as the
    illustration it is today.
- **The return.**
  - The script's `ladder` gains an optional spoken-word anchor for the start of the return.
  - The timeline plans a move to the anchor's view (YOU ARE HERE pulses there), then a descent ("in") to the first
    view that ends at `tl.end - 0.07`.
  - Without the anchor, `tl.back` keeps today's 0.5 s snap.
- **The script.** The real script gets the new payoff and the anchor word. The description gets the SDSS credit and the
  Gott et al. reference. `studio check` must pass, then render, then QC.

## Found while planning (my call, 2026-12-18)
- **The wall stood in the wrong place.**
  - The ladder lines rungs up side by side, so it put the wall's middle about 494 Mpc from YOU ARE HERE.
  - The paper puts it at a median of 310 Mpc ("at a median distance of about 310 Mpc stretching from 8.7h to 14h in
    R.A."). NASA's quote says "approximately one billion light years", which is about 307 Mpc.
- **A rung with a real map now stands where the data puts it.**
  - The wall is at its data distance, on the side of YOU ARE HERE that faces it.
  - Laniakea is centred on us, because Laniakea contains us.
  - Without a real map, the side-by-side line-up is unchanged.
- **The wall window is verified** against the paper (Gott et al. 2005, via the arXiv HTML, 2026-12-18).
  - "stretches from 8.7h to 13.7h (or 5 hours of right ascension)"
  - "at a distance of 215 – 370 Mpc"
  - "H0 … = 71 km/sec Mpc"

## Left to the builder
- How the descent passes the rungs: which bodies cross the frame, and its speed curve under QC flash.
- Dot size and brightness on a phone.
- The exact wall window, after reading the paper's figure.
