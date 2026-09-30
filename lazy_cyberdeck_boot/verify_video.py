#!/usr/bin/env python3
"""Inspect the rendered trailer for obvious failures.

    python verify_video.py [path/to/video.mp4]

Checks the container (duration, frame count, resolution, fps, audio stream),
decodes every frame to find black / blank frames outside the intended black
open and close, audits the layout (every visible text element must sit
inside the frame, clear of the edges) and writes output/contact_sheet.jpg.
Exits non-zero if a check fails.
"""

import argparse
import multiprocessing as mp
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

from cyberdeck import config, encode, fonts, gfx  # noqa: E402
from cyberdeck import timeline as T  # noqa: E402
from cyberdeck.compositor import compose, total_frames  # noqa: E402

EDGE_MARGIN = 24.0          # text closer than this to the frame edge is flagged
BLACK_OK = (0.0, 0.95)      # intended black open (seconds)
BLACK_OK_END = T.FADE_OUT_START + 0.35


def decode(path, sheet_every):
    import cv2
    import imageio_ffmpeg

    gen = imageio_ffmpeg.read_frames(str(path), pix_fmt="rgb24")
    meta = next(gen)
    w, h = meta["size"]
    means, stds, diffs, sheet = [], [], [], []
    prev = None
    for i, raw in enumerate(gen):
        f = np.frombuffer(raw, np.uint8).reshape(h, w, 3)
        small = cv2.resize(f, (240, 135), interpolation=cv2.INTER_AREA).astype(np.float32)
        means.append(float(small.mean()))
        stds.append(float(small.std()))
        if prev is not None:
            # fraction of thumbnail pixels that changed clearly (film grain
            # averages out at this size, real animation does not)
            diffs.append(float((np.abs(small - prev).max(axis=2) > 6.0).mean()))
        prev = small
        if i % sheet_every == 0:
            sheet.append((i, cv2.resize(f, (384, 216), interpolation=cv2.INTER_AREA)))
    return meta, np.array(means), np.array(stds), np.array(diffs), sheet


def contact_sheet(sheet, fps, path, cols=6):
    rows = (len(sheet) + cols - 1) // cols
    tile_w, tile_h, pad = 384, 216, 8
    img = Image.new("RGB", (cols * (tile_w + pad) + pad, rows * (tile_h + 28 + pad) + pad),
                    (24, 26, 28))
    d = ImageDraw.Draw(img)
    f = fonts.get("mono", 16)
    for k, (i, frame) in enumerate(sheet):
        x = pad + (k % cols) * (tile_w + pad)
        y = pad + (k // cols) * (tile_h + 28 + pad)
        img.paste(Image.fromarray(frame), (x, y + 24))
        d.text((x, y), f"{i / fps:5.2f}s  #{i}", font=f, fill=(200, 205, 208))
    img.save(path, quality=88)


def _audit_frame(i):
    gfx.AUDIT["enabled"] = True
    gfx.AUDIT["items"] = []
    compose(i / config.FPS, i)
    return i, list(gfx.AUDIT["items"])


def layout_audit(step, workers):
    frames = list(range(0, total_frames(), step))
    problems = []
    with mp.Pool(workers) as pool:
        for i, items in pool.imap(_audit_frame, frames, chunksize=2):
            for kind, label, (x0, y0, x1, y1) in items:
                outside = x0 < 0 or y0 < 0 or x1 > config.WIDTH or y1 > config.HEIGHT
                near = (x0 < EDGE_MARGIN or y0 < EDGE_MARGIN or x1 > config.WIDTH - EDGE_MARGIN
                        or y1 > config.HEIGHT - EDGE_MARGIN)
                if outside or near:
                    problems.append((i, "OUTSIDE" if outside else "EDGE", kind, label,
                                     (round(x0), round(y0), round(x1), round(y1))))
    return len(frames), problems


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("video", nargs="?", type=Path, default=config.OUTPUT_FILE)
    ap.add_argument("--audit-step", type=int, default=3, help="audit every Nth frame")
    ap.add_argument("--workers", type=int, default=min(8, mp.cpu_count()))
    args = ap.parse_args(argv)
    failures = []

    if not args.video.exists():
        print(f"FAIL: {args.video} does not exist - run `python render.py` first")
        return 1
    info = encode.probe(args.video)
    print(f"file      {args.video}  ({args.video.stat().st_size / 1e6:.1f} MB)")
    print(f"duration  {info['duration']:.3f}s")
    print(f"video     {info['video']}")
    print(f"audio     {info['audio'] or 'NONE'}")
    if not (25.0 <= (info["duration"] or 0) <= 30.0):
        failures.append(f"duration {info['duration']}s is outside 25-30s")
    if not info["video"] or "h264" not in info["video"] or "1920x1080" not in info["video"]:
        failures.append("video stream is not 1920x1080 H.264")
    if info["video"] and " 30 fps" not in info["video"]:
        failures.append("frame rate is not 30 fps")
    if not info["audio"]:
        print("warning   no audio stream (render with audio unless --no-audio was intended)")

    fps = config.FPS
    meta, means, stds, diffs, sheet = decode(args.video, sheet_every=36)
    n = len(means)
    print(f"frames    {n} decoded (expected {total_frames()})")
    if abs(n - total_frames()) > 1:
        failures.append(f"decoded {n} frames, expected {total_frames()}")
    t = np.arange(n) / fps
    first_black = means[0] < 1.0
    print(f"open      first frame mean luminance {means[0]:.2f} "
          f"({'black' if first_black else 'NOT black'})")
    if not first_black:
        failures.append("video does not start on black")
    print(f"close     last frame mean luminance {means[-1]:.2f}")
    if means[-1] > 1.0:
        failures.append("video does not end on black")
    body = (t > BLACK_OK[1]) & (t < BLACK_OK_END)
    dark = np.nonzero(body & (means < 4.0))[0]
    blank = np.nonzero(body & (stds < 2.0))[0]
    print(f"blank     {len(dark)} unexpected near-black frames, {len(blank)} featureless frames")
    if len(dark) or len(blank):
        failures.append(f"unexpected black/blank frames at t = "
                        f"{sorted(set((np.concatenate([dark, blank]) / fps).round(2).tolist()))[:12]}")
    still = diffs < 0.0002
    longest, run = 0, 0
    for s in still[body[1:]]:
        run = run + 1 if s else 0
        longest = max(longest, run)
    print(f"motion    longest static stretch {longest / fps:.2f}s")
    if longest / fps > 1.5:
        failures.append(f"a {longest / fps:.2f}s stretch has no visible motion")
    sheet_path = config.OUTPUT_DIR / "contact_sheet.jpg"
    contact_sheet(sheet, fps, sheet_path)
    print(f"sheet     {sheet_path}")

    audited, problems = layout_audit(args.audit_step, args.workers)
    print(f"layout    audited {audited} frames: {len(problems)} text element(s) outside the "
          f"frame or within {EDGE_MARGIN:.0f}px of an edge")
    for p in problems[:20]:
        print("          ", p)
    if problems:
        failures.append(f"{len(problems)} layout problem(s)")

    if failures:
        print("\nFAILED:")
        for f in failures:
            print("  -", f)
        return 1
    print("\nOK: all checks passed")
    return 0


if __name__ == "__main__":
    mp.freeze_support()
    sys.exit(main())
