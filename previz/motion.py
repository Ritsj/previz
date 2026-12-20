"""Does the generated video move like the guide?

For every pair of frames, dense optical flow (Farneback) gives three numbers for
the whole image: horizontal pan, vertical pan and zoom (flow along the radius
from the centre). Those series from the guide and from the generated video are
compared. Match = cosine similarity of the stacked series, from -1 (opposite
motion) through 0 (unrelated) to 1 (same motion). Per-axis correlations are kept
too, so you can see which part of the move was lost.
"""
import cv2
import numpy as np


def frames(path, width=212):
    cap = cv2.VideoCapture(str(path))
    out = []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        h = round(f.shape[0] * width / f.shape[1])
        out.append(cv2.cvtColor(cv2.resize(f, (width, h), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY))
    cap.release()
    return out


def series(path):
    fs = frames(path)
    if len(fs) < 3:
        raise ValueError(f"{path}: too few frames")
    h, w = fs[0].shape
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    rx, ry = xs - w / 2, ys - h / 2
    norm = np.sqrt(rx ** 2 + ry ** 2) + 1e-6
    rows = []
    for a, b in zip(fs, fs[1:]):
        f = cv2.calcOpticalFlowFarneback(a, b, None, 0.5, 3, 15, 3, 5, 1.2, 0)
        dx, dy = f[..., 0], f[..., 1]
        zoom = (dx * rx + dy * ry) / norm
        rows.append((np.median(dx), np.median(dy), float(np.mean(zoom))))
    return np.array(rows, dtype=np.float64)


def _corr(a, b):
    if a.std() < 1e-3 or b.std() < 1e-3:
        return None  # one side doesn't move on this axis
    return float(np.corrcoef(a, b)[0, 1])


def compare(guide, video):
    g, v = series(guide), series(video)
    n = min(len(g), len(v))
    g, v = g[:n], v[:n]
    cos = float((g * v).sum() / (np.linalg.norm(g) * np.linalg.norm(v) + 1e-9))
    names = ("pan_x", "pan_y", "zoom")
    return {
        "match": round(cos, 3),
        **{f"corr_{k}": (None if c is None else round(c, 3))
           for k, c in zip(names, (_corr(g[:, i], v[:, i]) for i in range(3)))},
        "guide_motion": round(float(np.abs(g).mean()), 3),
        "video_motion": round(float(np.abs(v).mean()), 3),
    }
