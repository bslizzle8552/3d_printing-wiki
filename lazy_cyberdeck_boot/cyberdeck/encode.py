"""ffmpeg plumbing: raw RGB frames in, H.264 MP4 out, optional AAC mux.

The ffmpeg binary comes from the imageio-ffmpeg wheel (a static build with
libx264), so no system ffmpeg install is needed. A system ffmpeg on PATH is
used as a fallback.
"""

import re
import shutil
import subprocess
import tempfile


def ffmpeg_exe():
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # pragma: no cover - depends on the machine
        exe = shutil.which("ffmpeg")
        if exe:
            return exe
    raise RuntimeError("ffmpeg not found: run `pip install -r requirements.txt` "
                       "(imageio-ffmpeg bundles it) or install ffmpeg on PATH.")


def _run(cmd):
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        tail = "\n".join(proc.stderr.strip().splitlines()[-15:])
        raise RuntimeError(f"ffmpeg failed ({proc.returncode}):\n{tail}")
    return proc


class VideoWriter:
    """Streams uint8 HxWx3 RGB frames into libx264 via a pipe."""

    def __init__(self, path, width, height, fps, crf=18, preset="slow"):
        self.path = str(path)
        self._log = tempfile.TemporaryFile()
        cmd = [
            ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}",
            "-r", str(fps), "-i", "-",
            "-an",
            # Convert RGB -> YUV with the BT.709 matrix HD players expect,
            # and tag the stream so colours are not shifted on playback.
            "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
            "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
            "-x264-params", "aq-mode=3",
            "-colorspace", "bt709", "-color_primaries", "bt709",
            "-color_trc", "bt709", "-color_range", "tv",
            "-movflags", "+faststart",
            self.path,
        ]
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=self._log)

    def write(self, frame):
        """Write one frame (uint8 HxWx3 array, or its raw RGB bytes)."""
        data = frame if isinstance(frame, (bytes, bytearray, memoryview)) else frame.tobytes()
        try:
            self.proc.stdin.write(data)
        except BrokenPipeError:
            self.close()  # raises with ffmpeg's own error message
            raise

    def close(self):
        if self.proc.stdin and not self.proc.stdin.closed:
            self.proc.stdin.close()
        rc = self.proc.wait()
        self._log.seek(0)
        err = self._log.read().decode("utf-8", "replace").strip()
        self._log.close()
        if rc != 0:
            raise RuntimeError(f"ffmpeg encoder failed ({rc}):\n{err[-2000:]}")


def mux_audio(video_path, wav_path, out_path):
    """Copy the video stream and add the soundtrack as AAC."""
    _run([
        ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(video_path), "-i", str(wav_path),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart",
        str(out_path),
    ])


def probe(path):
    """Minimal ffprobe replacement using `ffmpeg -i` (ffprobe is not bundled)."""
    proc = subprocess.run([ffmpeg_exe(), "-hide_banner", "-i", str(path)],
                          capture_output=True, text=True)
    info = {"video": None, "audio": None, "duration": None}
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", proc.stderr)
    if m:
        h, mnt, s = m.groups()
        info["duration"] = int(h) * 3600 + int(mnt) * 60 + float(s)
    for line in proc.stderr.splitlines():
        if "Stream #" in line and "Video:" in line:
            info["video"] = line.split("Video:", 1)[1].strip()
        elif "Stream #" in line and "Audio:" in line:
            info["audio"] = line.split("Audio:", 1)[1].strip()
    return info
