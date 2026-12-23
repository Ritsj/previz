"""A production: script -> characters -> greybox -> storyboard -> video -> QC -> cut.

productions/<name>/script.md and production.yaml are the inputs (written by a
person, or drafted with an LLM and edited). Everything generated goes to
runs/productions/<name>/; every step skips work whose output already exists,
so a step can be redone by deleting its files.

--video-model 14b writes to runs/productions/<name>-14b/ instead. It starts from
copies of the default run's approved characters, greybox and boards, so the two
video models get the same inputs and their QC can be compared side by side.

  check        shot list matches the greybox film; every shot fits one video clip
  characters   turnaround per character: front (Z-Image), then 3/4, side, back
               (FLUX.2 klein with the front as reference) -> sheet.jpg
  greybox      shaded and depth passes of the whole film (CPU)
  boards       per shot: greybox frame + character fronts -> storyboard panel (klein)
  video        per shot: Wan VACE with the shot's depth guide, the panel as reference
  qc           per shot: motion match vs greybox; VLM: is it the same character as
               the sheet? Plus a VLM check of every turnaround view vs the front.
  cut          trailer.mp4, animatic.mp4 (greybox), making-of.mp4 (greybox over final)
"""
import html
import io
import json
import shutil
import subprocess as sp
import time
from pathlib import Path

import yaml
from PIL import Image

from . import greybox, jobs, judge, motion, wan
from .comfy import Comfy, upload
from .run import GPU_MB, save_mp4

ROOT = Path(__file__).resolve().parent.parent
FPS = 16
VIEWS = {"three-quarter": "three-quarter view, turned 45 degrees to her left",
         "side": "side profile view, facing left",
         "back": "back view, seen from directly behind"}
# Which side of the image a character's left hip appears on, per view. Profile and
# three-quarter views are left out: there the VLM can't place an item by side.
LEFT_HIP_ON = {"front": "right", "back": "left"}
MIN_MOTION = 0.5  # below this the clip does not follow the greybox (s04 Hood: 0.25)
STEPS = ("check", "characters", "greybox", "boards", "video", "qc", "cut")


class Production:
    def __init__(self, name, video_model="1.3b"):
        if video_model not in wan.VACE_MODELS:
            raise SystemExit(f"unknown video model {video_model}; choose from {list(wan.VACE_MODELS)}")
        self.name = name
        self.video_model = video_model
        self.src = ROOT / "productions" / name
        self.cfg = yaml.safe_load((self.src / "production.yaml").read_text())
        base = ROOT / "runs" / "productions" / name
        self.out = base if video_model == "1.3b" else base.with_name(f"{name}-{video_model}")
        self.out.mkdir(parents=True, exist_ok=True)
        if self.out != base:  # same approved inputs as the default run
            for step in ("characters", "greybox", "boards"):
                if (base / step).is_dir() and not (self.out / step).exists():
                    shutil.copytree(base / step, self.out / step)
        self.exe, self.film = greybox.build(self.cfg["film"])
        self.shots = []
        for i, (spec, film_shot) in enumerate(zip(self.cfg["shots"], self.film["shots"]), 1):
            self.shots.append({**spec, "n": i, "id": f"s{i:02d}", "first": film_shot["first"],
                               "frames": film_shot["frames"], "film_name": film_shot["name"]})

    def p(self, *parts):
        path = self.out.joinpath(*parts)
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def wan_frames(self, shot):
        n = int(shot["frames"] * FPS / self.film["fps"])
        return (n - 1) // 4 * 4 + 1

    def look(self, names):
        chars = self.cfg["characters"]
        return " ".join(f"The {n} is {chars[n]['look']}." for n in names)

    # --- check ---------------------------------------------------------------
    def check(self):
        problems = []
        if len(self.cfg["shots"]) != len(self.film["shots"]):
            problems.append(f"shot list has {len(self.cfg['shots'])} shots, film has {len(self.film['shots'])}")
        for s in self.shots:
            if s["name"] != s["film_name"]:
                problems.append(f"{s['id']}: shot list says {s['name']!r}, film says {s['film_name']!r}")
            secs = s["frames"] / self.film["fps"]
            if secs > 81 / FPS:
                problems.append(f"{s['id']} {s['name']}: {secs:.1f} s is longer than one clip (5.06 s)")
            for c in s.get("characters", []):
                if c not in self.cfg["characters"]:
                    problems.append(f"{s['id']}: unknown character {c!r}")
        total = self.film["frames"] / self.film["fps"]
        self.p("check.json").write_text(json.dumps({"ok": not problems, "problems": problems,
                                                    "seconds": total, "shots": len(self.shots)}, indent=1))
        if problems:
            raise SystemExit("shot list check failed:\n  " + "\n  ".join(problems))
        print(f"check: {len(self.shots)} shots, {total:.1f} s, all fit one clip each")

    # --- GPU steps through ComfyUI -------------------------------------------
    def _image(self, comfy, graph, out_node, dst):
        png = comfy.run(graph, out_node)[0]
        Image.open(io.BytesIO(png)).save(dst)

    def characters(self, comfy):
        for name, spec in self.cfg["characters"].items():
            front = self.p("characters", name, "front.png")
            if not front.exists():
                jobs.update(activity=f"character {name}: front")
                prompt = (f"Full-body character reference photo, front view, standing straight, arms relaxed "
                          f"at the sides, whole body from head to boots in frame, plain light grey studio "
                          f"background, soft even light. The character is {spec['look']}. Photorealistic.")
                self._image(comfy, wan.zimage(prompt, self.cfg["seed"], 768, 1152, prefix=f"previz/{name}"),
                            "10", front)
            ref = upload(front, f"previz_{self.name}_{name}_front.png")
            for view, how in VIEWS.items():
                dst = self.p("characters", name, f"{view}.png")
                if dst.exists():
                    continue
                jobs.update(activity=f"character {name}: {view}")
                prompt = (f"The same person as in the image, with exactly the same face, hair, clothes, colours "
                          f"and items, full body from head to boots, {how}, standing straight, plain light grey "
                          f"studio background, soft even light. Photorealistic. The character is {spec['look']}.")
                self._image(comfy, wan.klein_edit(prompt, [ref], self.cfg["seed"], 768, 1152,
                                                  prefix=f"previz/{name}"), "97", dst)
            tiles = [Image.open(self.p("characters", name, f"{v}.png")).convert("RGB").resize((384, 576))
                     for v in ("front", *VIEWS)]
            sheet = Image.new("RGB", (384 * len(tiles), 576), "white")
            for i, t in enumerate(tiles):
                sheet.paste(t, (384 * i, 0))
            sheet.save(self.p("characters", name, "sheet.jpg"), quality=90)

    def greybox(self):
        for layer in ("guide", "depth"):
            dst = self.p("greybox", f"{layer}-1080.mp4")
            stamp = self.p("greybox", f"{layer}.build")
            if not (dst.exists() and stamp.exists() and stamp.read_text() == self.exe.name):
                jobs.update(activity=f"greybox {layer} pass")
                greybox.render(self.cfg["film"], layer, dst)
                stamp.write_text(self.exe.name)
        for s in self.shots:
            frame = self.p("greybox", f"{s['id']}.png")
            clip = self.p("greybox", f"{s['id']}-depth.mp4")
            shaded = self.p("greybox", f"{s['id']}-guide.mp4")
            if not frame.exists():
                sp.run(["ffmpeg", "-v", "error", "-y", "-i", str(self.p("greybox", "guide-1080.mp4")), "-vf",
                        f"select=eq(n\\,{s['first'] + 2})", "-frames:v", "1", str(frame)], check=True)
            for src, dst in (("depth", clip), ("guide", shaded)):
                if dst.exists():
                    continue
                a, b = s["first"], s["first"] + s["frames"]
                sp.run(["ffmpeg", "-v", "error", "-y", "-i", str(self.p("greybox", f"{src}-1080.mp4")), "-vf",
                        f"trim=start_frame={a}:end_frame={b},setpts=PTS-STARTPTS,fps={FPS},"
                        f"scale=-2:480:flags=lanczos,crop=848:480", "-frames:v", str(self.wan_frames(s)),
                        "-an", "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p", str(dst)], check=True)

    def boards(self, comfy):
        fronts = {n: upload(self.p("characters", n, "front.png"), f"previz_{self.name}_{n}_front.png")
                  for n in self.cfg["characters"]}
        for s in self.shots:
            dst = self.p("boards", f"{s['id']}.png")
            if dst.exists():
                continue
            jobs.update(activity=f"storyboard {s['id']} {s['name']}")
            grey = upload(self.p("greybox", f"{s['id']}.png"), f"previz_{self.name}_{s['id']}_grey.png")
            chars = s.get("characters", [])
            who = "".join(f" The {c} is the person shown in image {i + 2}." for i, c in enumerate(chars))
            prompt = (f"Turn image 1, a grey 3D blockout of a film shot, into a finished photorealistic film "
                      f"frame. Keep exactly the same camera angle, framing and composition, and the same "
                      f"positions and sizes of every building, object and person.{who} {s['prompt']} "
                      f"{self.look(chars)} {self.cfg['style']}")
            seed = self.cfg["seed"] + self.attempts().get(s["id"], 0)
            self._image(comfy, wan.klein_edit(prompt, [grey, *(fronts[c] for c in chars)], seed,
                                              1280, 720, prefix=f"previz/{self.name}"), "97", dst)

    def video(self, comfy, held):
        if missing := wan.missing_files(self.video_model):
            raise SystemExit(f"missing model files in ComfyUI/models: {missing}")
        timings = []
        for s in self.shots:
            dst = self.p("video", f"{s['id']}.mp4")
            if dst.exists():
                continue
            if held.revoked:
                return False
            left = sum(not self.p("video", f"{x['id']}.mp4").exists() for x in self.shots)
            per = sum(timings) / len(timings) if timings else {"1.3b": 400}.get(self.video_model, 1800)
            jobs.update(activity=f"video {s['id']} {s['name']}", eta_min=round(left * per / 60))
            control = upload(self.p("greybox", f"{s['id']}-depth.mp4"), f"previz_{self.name}_{s['id']}_depth.mp4")
            ref = upload(self.p("boards", f"{s['id']}.png"), f"previz_{self.name}_{s['id']}_board.png")
            prompt = f"{self.cfg['style']} {s['prompt']} {self.look(s.get('characters', []))}"
            t0 = time.time()
            pngs = comfy.run(wan.vace(prompt, self.cfg["seed"], self.wan_frames(s), control=control,
                                      reference=ref, prefix=f"previz/{self.name}/{s['id']}",
                                      model=self.video_model), wan.OUT)
            timings.append(time.time() - t0)
            save_mp4(pngs, dst)
            meta = self.p("video", "timings.json")
            t = json.loads(meta.read_text()) if meta.exists() else {}
            t[s["id"]] = round(timings[-1], 1)
            meta.write_text(json.dumps(t, indent=1))
        return True

    # --- storyboard gate (Ollama) -----------------------------------------------
    def attempts(self):
        f = self.p("boards", "attempts.json")
        return json.loads(f.read_text()) if f.exists() else {}

    def trait_checks(self, image, name):
        """One single-image question per trait in the character's `traits` list.
        Asking qwen3-vl to compare two images ("same clothes as image 2?") gave a bare
        "no" almost every time, even for matching images; one visible item per question
        on one image is the form that answers reliably."""
        return [{"character": name, "trait": t, **judge.ask(
            [image], f"Is there a person in the image with {t}? Judge only what is visible; "
                     f"pose, lighting and hood up or down do not matter.")}
                for t in self.cfg["characters"][name].get("traits", [])]

    def side_checks(self, image, name, view):
        """For items with a fixed side (`sides` in production.yaml, the character's own
        left or right hip), ask whether the item is on the image half where that hip shows
        in this view. A mirrored back view keeps the item but swaps its side; the trait
        checks can't see that. qwen3-vl places the satchel correctly on both halves of the
        front and back views when asked about one half of the image at a time."""
        if view not in LEFT_HIP_ON:
            return []
        out = []
        for item, hip in self.cfg["characters"][name].get("sides", {}).items():
            half = LEFT_HIP_ON[view] if hip == "left" else {"left": "right", "right": "left"}[LEFT_HIP_ON[view]]
            out.append({"character": name, "trait": f"{item} on the {hip} hip", **judge.ask(
                [image], f"Is {item} on the {half} half of the image, as the viewer sees it? "
                         f"Judge only where the item itself is in the picture.")})
        return out

    def board_gate(self, max_attempts=3):
        """Check every panel; move failures aside so the next boards() call redraws them
        with a new seed. Returns the shots still failing and out of attempts."""
        log = self.p("boards", "gate.json")
        gate = json.loads(log.read_text()) if log.exists() else {}
        attempts = self.attempts()
        stuck = []
        for s in self.shots:
            panel = self.p("boards", f"{s['id']}.png")
            tries = attempts.get(s["id"], 0)
            key = f"{s['id']}#{tries}"
            if key not in gate:
                jobs.update(activity=f"storyboard gate {s['id']} {s['name']}")
                checks = [judge.ask([panel], q) for q in s.get("checks", [])]
                for c in s.get("characters", []) if s.get("character_check", True) else []:
                    checks += self.trait_checks(panel, c)
                gate[key] = {"seed": self.cfg["seed"] + tries,
                             "passed": all(c["answer"] == "yes" for c in checks), "checks": checks}
                log.write_text(json.dumps(gate, indent=1))
            if gate[key]["passed"]:
                continue
            if tries + 1 >= max_attempts:
                stuck.append(s["id"])
                continue
            panel.rename(self.p("boards", "rejected", f"{s['id']}-seed{self.cfg['seed'] + tries}.png"))
            attempts[s["id"]] = tries + 1
            self.p("boards", "attempts.json").write_text(json.dumps(attempts, indent=1))
        return stuck

    def boards_pending(self):
        return [s["id"] for s in self.shots if not self.p("boards", f"{s['id']}.png").exists()]

    # --- QC (Ollama, after ComfyUI has let go of the GPU) ---------------------
    def qc(self):
        out = self.p("qc.json")
        report = json.loads(out.read_text()) if out.exists() else {"characters": {}, "shots": {}}
        for name in self.cfg["characters"]:
            for view in ("front", *VIEWS):
                key = f"{name}/{view}"
                if key in report["characters"]:
                    continue
                jobs.update(activity=f"qc character {key}")
                img = self.p("characters", name, f"{view}.png")
                checks = (self.trait_checks(img, name) if view != "front" else []) + self.side_checks(img, name, view)
                if not checks:
                    continue
                report["characters"][key] = {
                    "answer": "yes" if all(c["answer"] == "yes" for c in checks) else "no",
                    "observation": "; ".join(f"{c['trait']}: {c['answer']}" for c in checks),
                    "checks": checks}
                out.write_text(json.dumps(report, indent=1))
        for s in self.shots:
            if s["id"] in report["shots"] or not self.p("video", f"{s['id']}.mp4").exists():
                continue
            jobs.update(activity=f"qc {s['id']} {s['name']}")
            clip = self.p("video", f"{s['id']}.mp4")
            row = {"motion": motion.compare(self.p("greybox", f"{s['id']}-guide.mp4"), clip), "checks": []}
            n = self.wan_frames(s)
            picks = {"middle": n // 2, "last": n - 1}
            for c in s.get("characters", []):
                for label, index in picks.items():
                    img = _frame_rgb(clip, index)
                    row["checks"] += [{"frame": label, **t} for t in self.trait_checks(img, c)]
            m = row["motion"]["match"]
            row["passed"] = all(c["answer"] == "yes" for c in row["checks"]) and (m is None or m >= MIN_MOTION)
            report["shots"][s["id"]] = row
            out.write_text(json.dumps(report, indent=1))
        return report

    # --- cut ------------------------------------------------------------------
    def cut(self):
        clips = [self.p("video", f"{s['id']}.mp4") for s in self.shots]
        missing = [c.name for c in clips if not c.exists()]
        if missing:
            raise SystemExit(f"cut: missing clips {missing}")
        lst = self.p("cut", "clips.txt")
        lst.write_text("".join(f"file '{c}'\n" for c in clips))
        sp.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c:v", "libx264",
                "-crf", "16", "-pix_fmt", "yuv420p", str(self.p("cut", "trailer.mp4"))], check=True)
        greys = [self.p("greybox", f"{s['id']}-guide.mp4") for s in self.shots]
        lst2 = self.p("cut", "greys.txt")
        lst2.write_text("".join(f"file '{c}'\n" for c in greys))
        sp.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst2), "-c:v", "libx264",
                "-crf", "16", "-pix_fmt", "yuv420p", str(self.p("cut", "animatic.mp4"))], check=True)
        sp.run(["ffmpeg", "-v", "error", "-y", "-i", str(self.p("cut", "animatic.mp4")), "-i",
                str(self.p("cut", "trailer.mp4")), "-filter_complex",
                "[0:v]scale=848:480[a];[1:v]scale=848:480[b];[a][b]vstack=inputs=2[v]", "-map", "[v]",
                "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", str(self.p("cut", "making-of.mp4"))],
               check=True)
        self.board_page()

    def board_page(self):
        qc = json.loads(self.p("qc.json").read_text()) if self.p("qc.json").exists() else {"shots": {}, "characters": {}}
        rows = []
        for s in self.shots:
            q = qc["shots"].get(s["id"], {})
            verdict = "" if not q else ("QC pass" if q["passed"] else "QC fail")
            notes = "<br>".join(html.escape(f"{c['character']} ({c['frame']}) {c.get('trait', '')}: {c['answer']} — {c['observation']}")
                                for c in q.get("checks", []))
            m = q.get("motion", {}).get("match")
            rows.append(f"""<tr><td><b>{s['id']} {html.escape(s['name'])}</b><br>{s['frames'] / self.film['fps']:.1f} s
<br>{verdict}{f'<br>motion match {m:+.2f}' if m is not None else ''}</td>
<td><img src="../greybox/{s['id']}.png"></td><td><img src="../boards/{s['id']}.png"></td>
<td class="t">{html.escape(s['prompt'])}<p class="q">{notes}</p></td></tr>""")
        chars = "".join(f"<h3>{html.escape(n)}</h3><img class='sheet' src='../characters/{n}/sheet.jpg'>"
                        for n in self.cfg["characters"])
        cq = "<br>".join(html.escape(f"{k}: {v['answer']} — {v['observation']}") for k, v in qc["characters"].items())
        self.p("cut", "board.html").write_text(f"""<!doctype html><meta charset="utf-8">
<title>{html.escape(self.cfg['title'])} — storyboard</title>
<style>body{{font:14px system-ui;margin:24px;background:#16181c;color:#ddd}}td{{vertical-align:top;padding:6px}}
img{{width:320px;border-radius:4px}}img.sheet{{width:960px}}.t{{max-width:420px}}.q{{color:#9ab;font-size:12px}}</style>
<h1>{html.escape(self.cfg['title'])}</h1><p>Greybox frame → storyboard panel (FLUX.2 klein) → video (Wan VACE).</p>
<h2>Characters</h2>{chars}<p class="q">{cq}</p>
<h2>Shots</h2><table>{''.join(rows)}</table>""")


def _frame_rgb(path, index):
    import cv2
    cap = cv2.VideoCapture(str(path))
    cap.set(cv2.CAP_PROP_POS_FRAMES, index)
    ok, f = cap.read()
    cap.release()
    return Image.fromarray(cv2.cvtColor(f, cv2.COLOR_BGR2RGB))


def produce(name, steps=STEPS, video_model="1.3b"):
    prod = Production(name, video_model)
    name = prod.out.name
    jobs.update(state="running", run=f"production {name}", activity="check", progress=0, eta_min=0)
    try:
        if "check" in steps:
            prod.check()
        if "greybox" in steps:
            prod.greybox()
        comfy = Comfy()

        def gpu(work):
            done = False
            try:
                while not done:
                    with jobs.lease(f"production {name}", gpu_mb=GPU_MB, size=len(prod.shots),
                                    services=["comfyui"]) as held:
                        comfy.start()
                        done = work(held) is not False
                        comfy.unload()
            finally:
                comfy.stop()

        if "characters" in steps or "boards" in steps:
            def stills(held):
                if "characters" in steps:
                    prod.characters(comfy)
                if "boards" in steps:
                    prod.boards(comfy)
            gpu(stills)
            jobs.update(progress=.2)
        if "boards" in steps:  # gate: redraw failed panels with a new seed, up to 3 tries
            while True:
                stuck = prod.board_gate()
                if not prod.boards_pending():
                    break
                gpu(lambda held: prod.boards(comfy))
            if stuck:
                print(f"storyboard gate: still failing after 3 tries: {stuck} (kept, flagged for review)")
            jobs.update(progress=.3)
        if "video" in steps:
            gpu(lambda held: prod.video(comfy, held))
        if "qc" in steps:
            jobs.update(activity="qc", progress=.9)
            prod.qc()
        if "cut" in steps:
            prod.cut()
        qc = json.loads(prod.p("qc.json").read_text()) if prod.p("qc.json").exists() else {"shots": {}}
        passed = sum(r["passed"] for r in qc["shots"].values())
        jobs.finish(True, f"{name}: {len(prod.shots)} shots, QC {passed}/{len(qc['shots'])} pass")
    except BaseException as e:
        jobs.finish(False, f"production {name}: {type(e).__name__}: {e}"[:200])
        raise
    return prod
