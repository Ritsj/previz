"""One experiment: a greybox film, rendered, then generated as video in several variants.

runs/<run>/
  config.json            shot, prompts, seed, variants
  guide-1080.mp4         shaded greybox at the film's frame rate (for people)
  depth-1080.mp4         depth pass (white = near)
  greybox.mp4, depth.mp4  the same at 16 fps, 848x480, 4k+1 frames (for the model)
  ref.png                reference still, when a variant uses one
  video-<variant>.mp4    generated video
  results.jsonl          per variant: seconds, peak VRAM, motion match vs the guide
  compare.mp4            guide, depth and every variant side by side

Variants:
  text       prompt only: what the model does without a plan
  guide      prompt + depth guide
  guide+ref  prompt + depth guide + reference still for the look
"""
import io
import json
import subprocess as sp
import time
from pathlib import Path

from PIL import Image

from . import greybox, jobs, motion, wan
from .comfy import Comfy, VramSampler, upload

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs"
VARIANTS = ("text", "guide", "guide+ref")
GPU_MB = 7000


def read_jsonl(p):
    p = Path(p)
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()] if p.exists() else []


def append_jsonl(p, row):
    with open(p, "a") as f:
        f.write(json.dumps(row) + "\n")


def save_mp4(pngs, dst, fps=16):
    first = Image.open(io.BytesIO(pngs[0]))
    w, h = first.size
    enc = sp.Popen(["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "rawvideo", "-pixel_format", "rgb24",
                    "-video_size", f"{w}x{h}", "-framerate", str(fps), "-i", "pipe:0", "-an",
                    "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", str(dst)], stdin=sp.PIPE)
    for b in pngs:
        enc.stdin.write(Image.open(io.BytesIO(b)).convert("RGB").tobytes())
    enc.stdin.close()
    if enc.wait():
        raise RuntimeError(f"ffmpeg failed writing {dst}")


def compare_video(run_dir, variants):
    """Grid: guide | depth on top, variants below, each labelled."""
    tiles = [("greybox", "greybox"), ("depth", "depth guide")] + [(f"video-{v}", v) for v in variants]
    inputs, chains = [], []
    for i, (name, label) in enumerate(tiles):
        inputs += ["-i", str(run_dir / f"{name}.mp4")]
        chains.append(f"[{i}:v]scale=424:240,drawtext=text='{label}':x=8:y=8:fontsize=18:"
                      f"fontcolor=white:box=1:boxcolor=black@0.6:boxborderw=4[t{i}]")
    cols = 2 if len(tiles) <= 4 else 3
    layout = "|".join(f"{(i % cols) * 424}_{(i // cols) * 240}" for i in range(len(tiles)))
    graph = ";".join(chains) + ";" + "".join(f"[t{i}]" for i in range(len(tiles))) + \
        f"xstack=inputs={len(tiles)}:layout={layout}:fill=black:shortest=1[v]"
    sp.run(["ffmpeg", "-v", "error", "-nostdin", "-y", *inputs, "-filter_complex", graph, "-map", "[v]",
            "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", str(run_dir / "compare.mp4")], check=True)


def prepare(run_dir, shot):
    """CPU only: render the greybox passes and the model-sized control clips."""
    exe, info = greybox.build(shot["film"])
    stamp = run_dir / "film.build"  # re-render when the film's source changed
    fresh = stamp.exists() and stamp.read_text() == exe.name
    for layer in ("guide", "depth"):
        big = run_dir / f"{layer}-1080.mp4"
        if not (fresh and big.exists()):
            greybox.render(shot["film"], layer, big)
        small = run_dir / ("greybox.mp4" if layer == "guide" else "depth.mp4")
        frames = greybox.control_clip(big, small, frames=shot.get("frames", 81))
    stamp.write_text(exe.name)
    return frames, info


def generate(run_dir, shot, seed, variants):
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "config.json").write_text(json.dumps({"shot": shot, "seed": seed, "variants": variants}, indent=1))
    jobs.update(state="running", run=run_dir.name, activity="rendering greybox", progress=0, eta_min=0)
    frames, _ = prepare(run_dir, shot)
    done = {r["variant"] for r in read_jsonl(run_dir / "results.jsonl")}
    todo = [v for v in variants if v not in done]
    timings = [r["seconds"] for r in read_jsonl(run_dir / "results.jsonl")]
    if missing := wan.missing_files():
        raise SystemExit(f"missing model files in ComfyUI/models: {missing}")
    comfy = Comfy()
    try:
        while todo:
            with jobs.lease(f"{run_dir.name}", gpu_mb=GPU_MB, size=len(todo), services=["comfyui"]) as held:
                comfy.start()
                control = upload(run_dir / "depth.mp4", f"previz_{run_dir.name}_depth.mp4")
                ref = None
                if any("ref" in v for v in todo):
                    if not (run_dir / "ref.png").exists():
                        jobs.update(activity="reference still (Z-Image)")
                        png = comfy.run(wan.zimage(shot["reference"], seed), "10")[0]
                        Image.open(io.BytesIO(png)).save(run_dir / "ref.png")
                        comfy.unload()
                    ref = upload(run_dir / "ref.png", f"previz_{run_dir.name}_ref.png")
                while todo and not held.revoked:
                    v = todo[0]
                    left = len(todo) * (sum(timings) / len(timings) if timings else 300)
                    jobs.update(activity=f"{v}: {frames} frames", eta_min=round(left / 60),
                                progress=(len(variants) - len(todo)) / len(variants))
                    graph = wan.vace(shot["prompt"], seed, frames,
                                     control=control if "guide" in v else None,
                                     reference=ref if "ref" in v else None,
                                     strength=shot.get("strength", 1.0),
                                     prefix=f"previz/{run_dir.name}/{v.replace('+', '_')}")
                    if bad := comfy.missing_nodes(graph):
                        raise SystemExit(f"ComfyUI lacks nodes {bad}; update ComfyUI")
                    t0 = time.time()
                    with VramSampler(comfy.pid()) as vram:
                        pngs = comfy.run(graph, wan.OUT)
                    secs = time.time() - t0
                    out = run_dir / f"video-{v}.mp4"
                    save_mp4(pngs, out)
                    m = motion.compare(run_dir / "greybox.mp4", out)
                    row = {"variant": v, "seed": seed, "frames": len(pngs), "seconds": round(secs, 1),
                           "vram_mb": vram.peak_mb, **m}
                    append_jsonl(run_dir / "results.jsonl", row)
                    print(f"{v:10s} {secs:6.0f} s  {vram.peak_mb / 1024:.1f} GB  motion match {m['match']:+.2f}",
                          flush=True)
                    timings.append(secs)
                    todo.pop(0)
                    held.progress((len(variants) - len(todo)) / len(variants))
                comfy.unload()
        compare_video(run_dir, [v for v in variants if (run_dir / f"video-{v}.mp4").exists()])
        rows = read_jsonl(run_dir / "results.jsonl")
        summary = ", ".join(f"{r['variant']} {r['match']:+.2f}" for r in rows)
        jobs.finish(True, f"{run_dir.name}: motion match {summary}")
    except BaseException as e:
        jobs.finish(False, f"{run_dir.name}: {type(e).__name__}: {e}"[:200])
        raise
    finally:
        comfy.stop()
