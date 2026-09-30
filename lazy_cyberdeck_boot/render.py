#!/usr/bin/env python3
"""Render the Lazy Cyberdeck boot-sequence trailer.

    python render.py                    # -> output/lazy_cyberdeck_boot.mp4
    python render.py --no-audio         # skip the procedural soundtrack
    python render.py --workers 2        # limit parallel frame rendering
    python render.py --stills 2 9.8 15  # write PNG previews to output/stills/
"""

import os

# One math thread per worker process: frames are rendered in parallel instead.
for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_var, "1")

import argparse  # noqa: E402
import multiprocessing as mp  # noqa: E402
import shutil  # noqa: E402
import sys  # noqa: E402
import tempfile  # noqa: E402
import time  # noqa: E402
import traceback  # noqa: E402
from pathlib import Path  # noqa: E402

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from cyberdeck import config, encode, fonts  # noqa: E402
from cyberdeck.compositor import render_frame, total_frames  # noqa: E402


def _init_worker():
    try:
        import cv2

        cv2.setNumThreads(1)
    except Exception:
        pass


def _render_bytes(i):
    return render_frame(i).tobytes()


def _frames(n, workers):
    """Yield rendered frames (bytes) in order, in parallel when possible."""
    pool = None
    if workers > 1:
        try:
            pool = mp.Pool(workers, initializer=_init_worker)
        except (OSError, RuntimeError, ValueError) as exc:
            # Only a pool that cannot start falls back; errors raised while
            # rendering propagate, so frames are never duplicated or skipped.
            print(f"[render] multiprocessing unavailable ({exc}); rendering in one process")
    if pool is None:
        _init_worker()
        for i in range(n):
            yield _render_bytes(i)
        return
    with pool:
        yield from pool.imap(_render_bytes, range(n), chunksize=3)


def _fmt(seconds):
    m, s = divmod(int(seconds), 60)
    return f"{m}:{s:02d}"


def make_audio(duration, path):
    """Generate the soundtrack WAV. Returns True on success, never raises."""
    try:
        from cyberdeck import audio

        t0 = time.time()
        audio.write_wav(path, audio.render(duration))
        print(f"[audio] soundtrack generated in {time.time() - t0:.1f}s")
        return True
    except Exception:
        print("[audio] WARNING: soundtrack generation failed; continuing without audio.")
        traceback.print_exc()
        return False


def render_video(out_file, workers, with_audio=True, crf=18, preset="slow", frames=None):
    n = total_frames() if not frames else max(1, min(frames, total_frames()))
    duration = n / config.FPS
    print(f"[render] {config.WIDTH}x{config.HEIGHT} @ {config.FPS} fps, {n} frames "
          f"({duration:.2f}s), {workers} worker(s)")
    print("[render] fonts:\n" + fonts.describe())

    # Scratch files live next to the output so the final move is a rename.
    build = Path(tempfile.mkdtemp(prefix=".build_", dir=out_file.parent))
    try:
        wav = build / "soundtrack.wav"
        have_audio = with_audio and make_audio(duration, wav)

        # The video is encoded on its own first, so an audio problem can never
        # cost the (much slower) frame render.
        video_only = build / "video_only.mp4"
        writer = encode.VideoWriter(video_only, config.WIDTH, config.HEIGHT, config.FPS,
                                    crf=crf, preset=preset)
        t0 = time.time()
        step = max(1, n // 20)
        try:
            for i, frame in enumerate(_frames(n, workers)):
                writer.write(frame)
                done = i + 1
                if done % step == 0 or done == n:
                    el = time.time() - t0
                    eta = el / done * (n - done)
                    print(f"[render] {done:4d}/{n} frames  {100 * done / n:5.1f}%  "
                          f"elapsed {_fmt(el)}  eta {_fmt(eta)}", flush=True)
        finally:
            writer.close()
        print(f"[render] video encoded in {_fmt(time.time() - t0)}")

        if have_audio:
            try:
                encode.mux_audio(video_only, wav, out_file)
                print("[audio] soundtrack muxed (AAC 192 kbps)")
            except Exception as exc:
                print(f"[audio] WARNING: mux failed ({exc}); writing video without audio.")
                have_audio = False
        if not have_audio:
            os.replace(video_only, out_file)
    finally:
        shutil.rmtree(build, ignore_errors=True)

    info = encode.probe(out_file)
    size = out_file.stat().st_size / 1e6
    print(f"[done] {out_file}  ({size:.1f} MB)")
    print(f"       duration {info['duration']:.2f}s")
    print(f"       video    {info['video']}")
    print(f"       audio    {info['audio'] or 'none'}")
    return out_file


def write_stills(times):
    from PIL import Image

    folder = config.OUTPUT_DIR / "stills"
    folder.mkdir(parents=True, exist_ok=True)
    for t in times:
        i = min(total_frames() - 1, max(0, int(round(t * config.FPS))))
        path = folder / f"frame_{i:04d}_{i / config.FPS:05.2f}s.png"
        Image.fromarray(render_frame(i)).save(path)
        print(f"[still] {path}")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Render the Lazy Cyberdeck boot trailer.")
    ap.add_argument("--output", type=Path, default=config.OUTPUT_FILE,
                    help="output MP4 path (default: output/lazy_cyberdeck_boot.mp4)")
    ap.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1),
                    help="parallel frame renderers (default: CPU count, max 8)")
    ap.add_argument("--no-audio", action="store_true", help="skip the soundtrack")
    ap.add_argument("--crf", type=int, default=18, help="x264 quality (lower = better)")
    ap.add_argument("--preset", default="slow", help="x264 preset (e.g. medium, slow)")
    ap.add_argument("--stills", type=float, nargs="+", metavar="SECONDS",
                    help="only render PNG stills at these times")
    ap.add_argument("--frames", type=int, metavar="N",
                    help="only render the first N frames (quick test render)")
    args = ap.parse_args(argv)

    config.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.stills:
        write_stills(args.stills)
        return 0
    render_video(args.output, max(1, args.workers), not args.no_audio, args.crf, args.preset,
                 args.frames)
    return 0


if __name__ == "__main__":
    mp.freeze_support()
    sys.exit(main())
