# Lazy Cyberdeck: Boot Sequence Trailer

A Python project that generates a 29-second, 1920×1080, 30 fps H.264 "boot sequence /
launch trailer" for the **Lazy Cyberdeck**, a fictional handheld built around a
7" DSI display, a Raspberry Pi 4 and a single rotary encoder.

Everything is generated in code: no downloaded images, videos, audio files or fonts.
Graphics are signed-distance-field shapes, OpenCV anti-aliased lines, a small 3D engine
and a procedural camera feed. The soundtrack and every UI sound effect are synthesized
with NumPy.

## Quick start

You need Python 3.9 or newer. No system ffmpeg is required because the `imageio-ffmpeg`
wheel ships a static ffmpeg with libx264.

**macOS / Linux**

```bash
cd lazy_cyberdeck_boot
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python render.py
```

**Windows (PowerShell)**

```powershell
cd lazy_cyberdeck_boot
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python render.py
```

The finished video is written to **`output/lazy_cyberdeck_boot.mp4`**. The `output/`
directory is created automatically. A full render takes about 2–3 minutes on a 4-core
machine; frames are rendered in parallel on all cores (up to 8).

## Checking the result

```bash
python verify_video.py
```

`verify_video.py` decodes the MP4 and exits non-zero if any check fails. It checks that:

- The video is 25–30 s long, 1920×1080 H.264 at 30 fps, and has the expected frame count.
- An audio stream is present (a missing one is reported as a warning).
- It starts and ends on pure black.
- There are no unexpected black or featureless frames in between.
- There is no stretch longer than 1.5 s without visible motion.
- Every visible text element on every third frame sits inside the frame, at least 24 px
  from the edges (layout audit).

It also writes a contact sheet to `output/contact_sheet.jpg`.

## Options

| Command | What it does |
| --- | --- |
| `python render.py` | Full render with soundtrack (the default) |
| `python render.py --no-audio` | Silent video |
| `python render.py --workers 2` | Limit parallel frame rendering (use `1` for a single process) |
| `python render.py --stills 2 9.8 15.2` | Only write PNG previews at those times to `output/stills/` |
| `python render.py --crf 16 --preset slower` | Higher-quality, larger encode (default `--crf 18 --preset slow`) |
| `python render.py --output path/to/file.mp4` | Write somewhere else |

The audio is optional by design. If generating the soundtrack fails for any reason, the
error is printed and the video still renders, just without sound. The video is encoded
first and the soundtrack is muxed on afterwards, so a problem with the audio never costs
you the render.

## What the video shows

| Time (s) | Section |
| --- | --- |
| 0.0 – 0.7 | Pure black |
| 0.7 – 3.4 | The **LC** mark draws itself on and its green indicator lights. Title card: *LAZY CYBERDECK / PORTABLE AGENT TERMINAL* |
| 3.4 – 7.8 | The logo glides into the header. Boot diagnostics (DISPLAY … AGENT LINK) resolve one by one, with a live audio-bus waveform, CPU cores, a boot-progress dial, stats, a kernel log and a segmented progress bar |
| 7.8 – 10.9 | Home interface with four tiles: **CHATGPT, CODEX, CAD, DESKTOP**. Encoder-style brackets glide to CODEX, then a press |
| 10.9 – 17.0 | The CODEX tile expands into the app. **TASK: BUILD SOMETHING** is typed, then syntax-highlighted code streams in beside a plan checklist, generation telemetry and a wireframe preview |
| 17.0 – 21.5 | The preview expands into a CAD/robotics view: a shaded 4-DOF arm on a turntable with joint telemetry, a reach envelope, the tool-point trail and a view cube |
| 21.5 – 25.1 | A scan-line cut to a wrist-camera feed. Object candidates appear, then a **TARGET** box locks onto a 3D-printed gear |
| 25.1 – 29.2 | The target brackets glide to centre and frame the logo: *LAZY CYBERDECK / BUILD FROM THE COUCH.* Fade to black |

## Project layout

```
lazy_cyberdeck_boot/
├── render.py            # the one command: renders output/lazy_cyberdeck_boot.mp4
├── verify_video.py      # automated inspection + contact sheet
├── requirements.txt
└── cyberdeck/
    ├── config.py        # resolution, fps, paths, colour palette
    ├── timeline.py      # every key moment, shared by visuals and audio
    ├── easing.py        # easing curves, smooth noise
    ├── fonts.py         # cross-platform font discovery with fallbacks
    ├── gfx.py           # Canvas: masked text, SDF shapes, AA lines, glow layer
    ├── ui.py            # HUD components (panels, brackets, bars, status bar…)
    ├── logo.py          # the procedural LC mark
    ├── mesh3d.py        # meshes, camera, flat-shaded CAD renderer
    ├── post.py          # bloom, vignette, flicker, grain
    ├── compositor.py    # picks scenes per frame and blends the transitions
    ├── audio.py         # procedural soundtrack + sound effects -> WAV
    ├── encode.py        # ffmpeg pipe (libx264), AAC mux, probe
    └── scenes/          # boot, home, codex, cad, vision, outro
```

## How it works

- **Deterministic frames.** Every frame is a pure function of its index, so worker
  processes render frames in parallel. Frames are streamed in order as raw RGB into
  ffmpeg: libx264, yuv420p, BT.709-tagged, `-movflags +faststart`.
- **Drawing.** Pillow rasterises text into cached alpha masks at quarter-pixel positions,
  so fades and slow drifts stay smooth. Panels, circles, arcs and lines come from NumPy
  signed-distance fields, which gives exact anti-aliasing. OpenCV draws the waveforms
  and wireframes. Elements can also contribute to a glow layer that is blurred at low
  resolution and added back.
- **3D.** `mesh3d.py` does perspective projection, back-face culling, painter's-order flat
  shading, and draws only crease and silhouette edges. That gives the "shaded with visible
  edges" CAD look. The arm is posed with forward kinematics.
- **Camera feed.** The workbench is drawn once. Each frame then views it through a
  drifting perspective homography with sensor noise and exposure changes. The TARGET box
  goes through the same transform, so it tracks the gear exactly.
- **Audio.** `audio.py` synthesizes a pad (Dsus2 → B♭maj7 → Gm7 → Dadd9), kicks locked to
  the diagnostics cadence, and effects scheduled from `timeline.py`: logo chimes,
  diagnostic blips, detent clicks, keystrokes, per-token data ticks, whooshes, the
  lock-on beeps and a final boom. Everything runs through a convolution reverb.
- **MoviePy.** It isn't used. MoviePy drives the same imageio-ffmpeg backend used here;
  writing to ffmpeg directly avoids MoviePy's 1.x → 2.x API break and makes
  parallel frame rendering straightforward.

## Customising

- Timing of every beat: `cyberdeck/timeline.py`. Audio cues follow automatically.
- Colours: `cyberdeck/config.py`.
- The generated code shown in Codex: the `CODE` string in `cyberdeck/scenes/codex.py`.
- Fonts are picked automatically: Liberation/DejaVu on Linux, Helvetica/Menlo on macOS,
  Segoe UI/Consolas on Windows, with Pillow's built-in font as a last resort. To force a
  face, point `LC_FONT_SANS`, `LC_FONT_SANS_BOLD`, `LC_FONT_MONO` or `LC_FONT_MONO_BOLD`
  at a `.ttf`, `.otf` or `.ttc` file.

## Troubleshooting

- **`ffmpeg not found`**: re-run `pip install -r requirements.txt` (imageio-ffmpeg
  provides ffmpeg), or install ffmpeg with libx264 on your `PATH`.
- **Rendering is slow or uses too much memory**: `python render.py --workers 2`.
- **Type looks different from the sample render**: the fonts on your system differ. See
  *Customising* above.
