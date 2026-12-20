"""Build and render greybox films with the C++ Motion Guide engine on Linux.

The engine (https://github.com/cth9191/cpp-motion-guide, MIT) ships launchers for
Windows and macOS only. Its portable CPU renderer builds fine with clang++ on
Linux, so this module does the build and the FFmpeg pipe itself. The engine is
cloned into vendor/ at a pinned commit; films live in films/<name>/film.cpp here
or in the engine's own films/ folder.
"""
import hashlib
import json
import re
import shutil
import subprocess as sp
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENDOR = ROOT / "vendor" / "cpp-motion-guide"
ENGINE_REPO = "https://github.com/cth9191/cpp-motion-guide"
ENGINE_COMMIT = "59217c675c8528a8ebcd5c2c71b4d9f5f5cad00d"
BUILD = ROOT / "runs" / ".build"
PASSES = {"guide": 0, "wire": 1, "depth": 2, "ids": 3}
FLAGS = ["-std=c++17", "-O3", "-fdeclspec", "-Wno-ignored-attributes", "-pthread"]


def fetch_engine():
    if (VENDOR / "engine" / "cpu.cpp").is_file():
        return
    VENDOR.parent.mkdir(parents=True, exist_ok=True)
    sp.run(["git", "clone", "-q", ENGINE_REPO, str(VENDOR)], check=True)
    sp.run(["git", "-C", str(VENDOR), "checkout", "-q", ENGINE_COMMIT], check=True)


def film_dir(name):
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,49}", name):
        raise ValueError("film names are short, lowercase: e.g. tavern-door")
    for base in (ROOT / "films", VENDOR / "films"):
        if (base / name / "film.cpp").is_file():
            return base / name
    raise ValueError(f"unknown film {name!r}; see `previz films`")


def films():
    fetch_engine()
    out = {}
    for base in (VENDOR / "films", ROOT / "films"):
        for f in sorted(base.glob("*/film.cpp")):
            out[f.parent.name] = f.parent
    return out


def _hash(paths):
    h = hashlib.sha256()
    for p in paths:
        h.update(p.read_bytes())
    return h.hexdigest()[:16]


def build(name):
    """Compile the film with the CPU renderer. Returns (exe, info)."""
    fetch_engine()
    folder = film_dir(name)
    engine = VENDOR / "engine"
    sources = sorted(p for p in folder.rglob("*") if p.suffix in (".cpp", ".hpp", ".h"))
    key = _hash([*sources, *(engine / f for f in ("cpu.cpp", "api.hpp", "scene.hpp", "film.hpp"))])
    exe = BUILD / f"{name}-{key}"
    if not exe.is_file():
        BUILD.mkdir(parents=True, exist_ok=True)
        cxx = shutil.which("clang++")
        if not cxx:
            raise RuntimeError("clang++ not found (pacman -S clang)")
        tmp = exe.with_suffix(".tmp")
        sp.run([cxx, *FLAGS, "-I", str(engine), str(folder / "film.cpp"), str(engine / "cpu.cpp"),
                "-o", str(tmp)], check=True)
        tmp.replace(exe)
    lines = sp.check_output([exe], text=True).splitlines()
    fps, shots, first = int(lines[0]), [], 0
    for i, line in enumerate(lines[1:], 1):
        n, title = line.split("\t", 1)
        shots.append({"shot": i, "name": title, "first": first, "frames": int(n)})
        first += int(n)
    return exe, {"film": name, "fps": fps, "frames": first, "shots": shots}


def render(name, layer, dst):
    """Render the whole film in one pass to a 1080p MP4 at the film's own frame rate."""
    exe, info = build(name)
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    enc = ["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "rawvideo", "-framerate", str(info["fps"]),
           "-pixel_format", "rgb24", "-video_size", "1920x1080", "-i", "pipe:0",
           "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "14", "-pix_fmt", "yuv420p", str(dst)]
    src = sp.Popen([exe, "0", str(info["frames"]), str(PASSES[layer]), "0"], stdout=sp.PIPE,
                   stderr=sp.DEVNULL)
    sp.run(enc, stdin=src.stdout, check=True)
    if src.wait():
        raise RuntimeError(f"{name}: renderer failed")
    return info


def control_clip(src, dst, fps=16, width=848, height=480, frames=81):
    """Resample a guide to what Wan wants: 16 fps, 480p, 4k+1 frames."""
    probe = json.loads(sp.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
                                        "-show_entries", "stream=r_frame_rate,nb_frames",
                                        "-of", "json", str(src)]))["streams"][0]
    num, den = map(int, probe["r_frame_rate"].split("/"))
    available = int(int(probe["nb_frames"]) * fps * den / num)
    frames = min(frames, (available - 1) // 4 * 4 + 1)
    if frames < 5:
        raise ValueError("guide is too short for a video model (needs 5+ frames at 16 fps)")
    sp.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", str(src), "-vf",
            f"fps={fps},scale=-2:{height}:flags=lanczos,crop={width}:{height}",
            "-frames:v", str(frames), "-an", "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p",
            str(dst)], check=True)
    return frames
