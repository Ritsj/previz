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

# Production test: "The Last Room", 2026-12-20

A 6-shot, 23 s tavern trailer (`productions/tavern/`), run end to end with
`previz produce tavern`: about 75 minutes on an RTX 3070 Ti, most of it the
six Wan clips.

![storyboard](docs/tavern-boards.jpg)

Storyboard panels (FLUX.2 klein: greybox frame + character fronts). Panels the
gate rejected first: s02 with the hood down, s03 with two travellers.

![making-of](docs/tavern-making-of.jpg)

Greybox (top) against the final clip (below) for each shot.

| Shot | Motion match | Traits in frame | QC |
|---|---|---|---|
| s01 Square | 0.80 | no: traveller too small and dark to see | fail |
| s02 Doorstep | 0.71 | yes | pass |
| s03 Threshold | 0.77 | yes | pass |
| s04 Hood | 0.25 | yes | fail: the hood never comes down |
| s05 Stranger | 0.89 | yes | pass |
| s06 Map | 0.86 | yes | pass |

## What the gates caught, and what they got wrong

- **Shot questions on one image work.** "Exactly one person?" caught the
  doubled traveller in s03; the redraw passed.
- **Comparing two images does not.** The first version asked qwen3-vl:8b
  "is the person in image 1 dressed like the reference in image 2?". It
  answered a bare "no" (no observation) for 5 of 6 turnaround views and most
  panels, all of which match by eye. It sent good panels back for redraws and
  was dropped.
- **Its replacement: one question per visible trait** listed in
  `production.yaml` ("a long dark green cloak", "a brown leather bag or
  satchel"). Re-run on the same images: 13 of 13 board panels and 6 of 6
  views pass, and it still fails s01, where the traveller is a few dark pixels.
- **Motion match catches a missing action.** s04 asks for the hood to come
  down; the clip keeps it up and scores 0.25 against 0.71–0.89 for the rest.
  QC now fails clips below 0.5.
- **Not caught at first:** the satchel switches hip between the front and
  back views of the turnaround. Per-trait questions check that an item is
  there, not where it is. Fixed on 2026-12-23: a character can list `sides:`
  (which hip an item is on), and the QC asks which half of the image the item
  is on in the front and back views, one half per question. qwen3-vl answered
  4 of 4 such questions correctly on this sheet, and the QC now fails the
  mirrored back view.

## Verdict

The pipeline holds together: script and greybox fix the layout and timing,
the boards fix the look, and the gates stop the obvious errors before GPU
time is spent on video. The weak link is the video model: VACE 1.3B follows
the depth guide but drifts from the board toward a darker, game-like render.
The next step was a larger video model on the same guides and boards (below).

# VACE 1.3B vs 14B, 2026-12-23

The same production with `previz produce tavern --video-model 14b`: Wan 2.1
VACE 14B as a Q4_K_S GGUF (10.6 GB), the same greyboxes, boards, prompts and
seed. Only the video model changes.

![Storyboard, VACE 1.3B and VACE 14B for shots s01 to s04](docs/tavern-1.3b-vs-14b.jpg)

Frames 2.5 s before the end of each clip.

| Shot | Motion 1.3B | Motion 14B | QC 1.3B | QC 14B |
|---|---|---|---|---|
| s01 Square | 0.80 | 0.83 | fail: traveller not visible | **pass** |
| s02 Doorstep | 0.71 | 0.85 | pass | pass |
| s03 Threshold | 0.77 | 0.73 | pass | pass |
| s04 Hood | 0.25 | 0.31 | fail: hood stays up | fail: seen from behind, satchel hidden |
| s05 Stranger | 0.89 | 0.92 | pass | pass |
| s06 Map | 0.86 | 0.84 | pass | fail: the stranger's head is out of frame |
| **Total** | 0.71 avg | 0.74 avg | 4/6 | 4/6 |

Time per clip: about 5.5 min for 1.3B and 25.5 min for 14B (4.6×) on the
RTX 3070 Ti. The 14B model doesn't fit in 8 GB, so ComfyUI keeps most of it
in system RAM.

- **14B keeps the look.** Light, colour and set dressing stay close to the
  boards (s01, s03), where 1.3B turned every shot dark and game-like.
- **It doesn't raise the pass rate.** It fixes s01 but frames s06 tighter
  than the board and turns the traveller away in s04. Both new failures are
  real: checked by eye against the frames.
- **Greybox geometry shows through** in s02: a flat blue-grey wedge where the
  greybox wall is.
- **s04 fails with both models**, so the shot itself needs work, such as a
  stronger first frame or a reframed greybox, more than the model does.

The choice depends on the step: 1.3B for fast iteration on timing and layout,
14B for clips that have to match the approved boards.
