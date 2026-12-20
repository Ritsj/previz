# Results, 2026-12-20

RTX 3070 Ti (8 GB), Wan 2.1 VACE 1.3B fp16, 848x480, 16 fps, 20 steps, seed 1.
One seed per shot, so this is a first look, not a benchmark.

| Shot | Variant | Motion match | Seconds | Peak VRAM |
|---|---|---|---|---|
| ball (4 s, cut at 2 s) | text | 0.29 | 316 | 6.8 GB |
| | guide | 0.59 | 320 | 5.6 GB |
| | guide+ref | **0.64** | 341 | 6.5 GB |
| tavern (5 s, cut at 2.5 s) | text | 0.34 | 445 | 6.9 GB |
| | guide | 0.72 | 442 | 6.9 GB |
| | guide+ref | **0.77** | 496 | 5.5 GB |

The greybox itself renders in about 4 seconds on the CPU, so blocking and
re-timing a shot costs nothing next to one 5–8 minute generation.

## What the frames show

**Tavern, wide (1 s).** Both guided versions put the building, barrels,
traveller and horizon where the greybox has them. Prompt-only invents its own
over-the-shoulder framing from the first frame.

![tavern wide](docs/tavern-wide.jpg)

**Tavern, after the cut (4.6 s).** The guided versions cut to the
over-the-shoulder shot on the right frame and keep the lantern and doorway in
place. In `guide` the door opens onto a lit interior as planned; in
`guide+ref` the door stays shut (the reference still shows a closed door).
Prompt-only never cuts.

![tavern door](docs/tavern-door.jpg)

**Ball, close tracking (3.2 s).** Same story: the guided versions keep the
pillar rhythm and the close-up framing. Guide-only painted the depth gradient
as a striped floor; the reference still fixed the materials.

![ball](docs/ball-track.jpg)

## Verdict

- **The guide works for what it promises:** composition, camera move and cut
  timing follow the greybox. Motion match roughly doubles (0.29→0.64,
  0.34→0.77) and the cut lands on the planned frame every time.
- **Reference stills help the look** (materials, colour) and nudge motion
  match up a little, but can override action the prompt and guide ask for
  (the closed door).
- **Limits:** VACE 1.3B at 480p looks like a draft: soft faces, flicker,
  some melting. It is good for previz and animatics, not final shots. A
  bigger model (VACE 14B GGUF, or a cloud model) would take the same guide.
- **Metric caveat:** motion match uses whole-frame optical flow; flat greybox
  surfaces give weak flow, so 1.0 is not reachable. Treat it as a relative
  score between variants of the same shot.
