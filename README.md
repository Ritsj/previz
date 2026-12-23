# previz

Plan a shot as a **greybox** first, then let a **local video model follow it**.

![The Last Room: six storyboard panels](docs/tavern-boards.jpg)

*Storyboard for "The Last Room", a 23 s trailer made end to end with
`previz produce`: script, characters, greybox, boards, video, QC and cut, on
one 8 GB GPU.*

## At a glance

- **A production pipeline, not single clips.** Script → shot list → character
  turnarounds → C++ greybox → storyboard → Wan VACE video → QC → cut. Every
  step writes a file a person can review, and every step resumes where it
  stopped.
- **Measured.** The greybox guide raises motion match from 0.29 to 0.64 and
  from 0.34 to 0.77 against prompt-only video ([RESULTS](RESULTS.md)).
- **Quality gates with a local vision model** (qwen3-vl): storyboard panels and
  clips are checked one visible detail at a time. Failed panels are redrawn,
  failed clips are flagged. 4 of 6 clips pass, and both failures are real
  errors.
- **Models compared on the same inputs:** VACE 1.3B against 14B (GGUF). 14B
  keeps the storyboard's light and set, takes 4.6× longer per clip, and passes
  the same number of clips.
- **Runs locally** on an RTX 3070 Ti (8 GB), shares the GPU with local LLMs
  through a job scheduler and reports progress to a dashboard.

## How it works

The idea comes from Chase AI's
[C++ Motion Guide](https://github.com/cth9191/cpp-motion-guide) (MIT): block
camera moves and timing with simple 3D shapes in a tiny C++ renderer, check the
cuts, and only then spend money on video generation. That workflow uses paid
cloud models. This repo runs it on one 8 GB GPU instead and measures whether
the guide actually helps:

```
films/tavern/film.cpp ──► greybox (C++, CPU, seconds) ──► guide.mp4 + depth.mp4
                                                              │
shots.yaml prompt ─────────► Wan 2.1 VACE 1.3B or 14B (ComfyUI) ◄┘ depth as control video
reference prompt ─► Z-Image Turbo ─► ref.png ──────────┘        (optional look reference)
                                                              │
                         motion match: optical flow of the result vs the guide
```

Each run makes three variants with the same prompt and seed:

| Variant | Inputs | Question it answers |
|---|---|---|
| `text` | prompt | What does the model do without a plan? |
| `guide` | prompt + depth guide | Does it follow the camera move, timing and cut? |
| `guide+ref` | prompt + depth guide + reference still | Does a still pin down the look without breaking the motion? |

**Motion match** compares frame-to-frame camera motion (horizontal pan, vertical
pan, zoom from dense optical flow) between the greybox and each result: 1 = same
motion, 0 = unrelated. A sanity check on the ball guide: the guide against
itself scores 1.00, against itself played backwards 0.13.

## Use

```sh
uv venv && uv pip install -e .
previz films                 # greybox films (the engine's own + films/ here)
previz guide tavern          # render the greybox only: CPU, about 4 seconds
previz run tavern --seed 1   # guide + 3 video variants + runs/<run>/compare.mp4
previz results <run>
previz status --json         # job status for a dashboard
```

Needs: clang++, ffmpeg, a running ComfyUI with Wan 2.1 VACE 1.3B
(`wan2.1_vace_1.3B_fp16`, `umt5_xxl_fp8_e4m3fn_scaled`, `wan_2.1_vae`) and, for
reference stills, Z-Image Turbo GGUF. `previz produce <name> --video-model 14b`
uses VACE 14B instead (`Wan2.1_14B_VACE-Q4_K_S.gguf` via ComfyUI-GGUF; about
4.6× slower on 8 GB, as most of it is offloaded to system RAM). The engine is cloned into `vendor/` at a
pinned commit on first use.

## Productions: script to trailer

`previz produce <name>` runs a whole short from `productions/<name>/`
(`script.md` + `production.yaml`) through every step, each one checked before
the next spends GPU time:

| Step | Tool | Gate |
|---|---|---|
| check | yaml + film | shot names match the film, every shot fits one 5 s clip |
| characters | Z-Image front, FLUX.2 klein 3/4, side, back | VLM: each listed trait visible in every view |
| greybox | C++ engine | per-shot guide, depth and keyframe |
| boards | klein edit: greybox frame + character fronts | VLM: shot questions + traits; failures redrawn with a new seed, up to 3 tries |
| video | Wan VACE: depth guide + board as reference | |
| qc | optical flow + VLM | motion match vs greybox; traits in middle and last frame |
| cut | ffmpeg | `trailer.mp4`, `animatic.mp4`, `making-of.mp4`, `board.html` |

The VLM judge is qwen3-vl:8b in Ollama. It only gets single-image yes/no
questions about one visible thing ("a long dark green cloak?"): asked to
compare two images, it answered a bare "no" almost every time.

```sh
previz produce tavern                       # all steps, about 75 min on an 8 GB GPU
previz produce tavern --steps qc,cut        # redo some steps; finished work is kept
```

## Linux port of the engine

The upstream repo ships launchers for Windows (Direct3D 11) and macOS (Metal).
Its portable CPU renderer compiles as-is on Linux with
`clang++ -fdeclspec`; `previz/greybox.py` does the build and pipes raw frames
to FFmpeg. Passes: `guide` (shaded), `wire`, `depth` (white = near) and `ids`
(flat colour per object group). The depth pass is what the video model gets.

## Write a film

A film is one C++ file: shots with frame counts, and a `stage(Scene&, Beat&)`
function that places boxes, tubes and balls and sets the camera for each
frame. See `films/tavern/film.cpp` (a traveller crosses a square to a tavern;
wide push-in, cut to over-the-shoulder as the door opens) and the engine's
`films/starter`. Add the shot to `shots.yaml` with a video prompt and a
reference prompt.
