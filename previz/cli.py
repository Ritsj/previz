import argparse
import json
import time
from pathlib import Path

import yaml

from . import greybox, jobs
from .run import RUNS, VARIANTS, generate, prepare, read_jsonl

ROOT = Path(__file__).resolve().parent.parent


def load_shots():
    return yaml.safe_load((ROOT / "shots.yaml").read_text())


def main():
    ap = argparse.ArgumentParser(prog="previz", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("films", help="list greybox films")
    p = sub.add_parser("guide", help="render a film's greybox passes only (CPU, seconds)")
    p.add_argument("shot")
    p = sub.add_parser("run", help="render the guide, then generate each variant on the GPU")
    p.add_argument("shot", help="a key in shots.yaml")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--variants", default=",".join(VARIANTS))
    p.add_argument("--name", help="run folder name (default: date_shot_seed)")
    p = sub.add_parser("produce", help="run a production (productions/<name>/) through every step")
    p.add_argument("name")
    p.add_argument("--steps", default="all", help="comma list of: check,characters,greybox,boards,video,qc,cut")
    p.add_argument("--video-model", default="1.3b", choices=["1.3b", "14b"],
                   help="Wan VACE model; 14b writes to runs/productions/<name>-14b/")
    p = sub.add_parser("results", help="print a run's results")
    p.add_argument("run")
    p = sub.add_parser("status", help="job status for the dashboard")
    p.add_argument("--json", action="store_true")
    a = ap.parse_args()

    if a.cmd == "films":
        for name, folder in greybox.films().items():
            _, info = greybox.build(name)
            print(f"{name:16s} {info['frames'] / info['fps']:5.1f} s  {len(info['shots'])} shots  {folder}")
    elif a.cmd == "guide":
        shot = load_shots()[a.shot]
        d = RUNS / "guides" / a.shot
        d.mkdir(parents=True, exist_ok=True)
        frames, _ = prepare(d, shot)
        print(f"{d}/guide-1080.mp4, depth-1080.mp4; model clips: {frames} frames at 16 fps")
    elif a.cmd == "run":
        shots = load_shots()
        variants = [v.strip() for v in a.variants.split(",")]
        if bad := set(variants) - set(VARIANTS):
            raise SystemExit(f"unknown variants {bad}; choose from {VARIANTS}")
        name = a.name or f"{time.strftime('%Y-%m-%d')}_{a.shot}_s{a.seed}"
        generate(RUNS / name, shots[a.shot], a.seed, variants)
        print(f"compare: {RUNS / name / 'compare.mp4'}")
    elif a.cmd == "produce":
        from .production import STEPS, produce
        steps = STEPS if a.steps == "all" else tuple(x.strip() for x in a.steps.split(","))
        if bad := set(steps) - set(STEPS):
            raise SystemExit(f"unknown steps {bad}; choose from {STEPS}")
        prod = produce(a.name, steps, a.video_model)
        print(f"outputs: {prod.out}")
    elif a.cmd == "results":
        for r in read_jsonl(RUNS / a.run / "results.jsonl"):
            print(json.dumps(r))
    elif a.cmd == "status":
        s = jobs.status()
        print(json.dumps(s) if a.json else "\n".join(f"{k}: {v}" for k, v in s.items()))
