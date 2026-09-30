"""Cross-platform font discovery.

No font files ship with the project. We look for common system fonts on
Linux, macOS and Windows, then ask fontconfig, and finally fall back to the
scalable font embedded in Pillow (>= 10.1), so rendering never fails because
of a missing font. Set LC_FONT_SANS / LC_FONT_SANS_BOLD / LC_FONT_MONO /
LC_FONT_MONO_BOLD to a .ttf/.otf/.ttc path to force a specific face.
"""

import os
import shutil
import subprocess
from functools import lru_cache

from PIL import ImageFont

# (path, face index for .ttc collections)
_CANDIDATES = {
    "sans": [
        ("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", 0),
        ("/usr/share/fonts/liberation-sans/LiberationSans-Regular.ttf", 0),
        ("/usr/share/fonts/TTF/LiberationSans-Regular.ttf", 0),
        ("/usr/share/fonts/truetype/inter/Inter-Regular.ttf", 0),
        ("/usr/share/fonts/truetype/roboto/unhinted/RobotoTTF/Roboto-Regular.ttf", 0),
        ("/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf", 0),
        ("/usr/share/fonts/truetype/freefont/FreeSans.ttf", 0),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 0),
        ("/usr/share/fonts/TTF/DejaVuSans.ttf", 0),
        ("/System/Library/Fonts/HelveticaNeue.ttc", 0),
        ("/System/Library/Fonts/Helvetica.ttc", 0),
        ("/Library/Fonts/Arial.ttf", 0),
        ("/System/Library/Fonts/Supplemental/Arial.ttf", 0),
        ("C:/Windows/Fonts/segoeui.ttf", 0),
        ("C:/Windows/Fonts/arial.ttf", 0),
    ],
    "sans_bold": [
        ("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf", 0),
        ("/usr/share/fonts/liberation-sans/LiberationSans-Bold.ttf", 0),
        ("/usr/share/fonts/TTF/LiberationSans-Bold.ttf", 0),
        ("/usr/share/fonts/truetype/inter/Inter-SemiBold.ttf", 0),
        ("/usr/share/fonts/truetype/roboto/unhinted/RobotoTTF/Roboto-Medium.ttf", 0),
        ("/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf", 0),
        ("/usr/share/fonts/truetype/freefont/FreeSansBold.ttf", 0),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 0),
        ("/usr/share/fonts/TTF/DejaVuSans-Bold.ttf", 0),
        ("/System/Library/Fonts/HelveticaNeue.ttc", 1),
        ("/System/Library/Fonts/Helvetica.ttc", 1),
        ("/Library/Fonts/Arial Bold.ttf", 0),
        ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 0),
        ("C:/Windows/Fonts/segoeuib.ttf", 0),
        ("C:/Windows/Fonts/arialbd.ttf", 0),
    ],
    "mono": [
        ("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 0),
        ("/usr/share/fonts/TTF/DejaVuSansMono.ttf", 0),
        ("/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Regular.ttf", 0),
        ("/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf", 0),
        ("/usr/share/fonts/liberation-mono/LiberationMono-Regular.ttf", 0),
        ("/usr/share/fonts/truetype/noto/NotoSansMono-Regular.ttf", 0),
        ("/usr/share/fonts/truetype/freefont/FreeMono.ttf", 0),
        ("/System/Library/Fonts/SFNSMono.ttf", 0),
        ("/System/Library/Fonts/Menlo.ttc", 0),
        ("/System/Library/Fonts/Monaco.ttf", 0),
        ("C:/Windows/Fonts/consola.ttf", 0),
        ("C:/Windows/Fonts/cour.ttf", 0),
    ],
    "mono_bold": [
        ("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 0),
        ("/usr/share/fonts/TTF/DejaVuSansMono-Bold.ttf", 0),
        ("/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Bold.ttf", 0),
        ("/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf", 0),
        ("/usr/share/fonts/liberation-mono/LiberationMono-Bold.ttf", 0),
        ("/usr/share/fonts/truetype/noto/NotoSansMono-Bold.ttf", 0),
        ("/usr/share/fonts/truetype/freefont/FreeMonoBold.ttf", 0),
        ("/System/Library/Fonts/Menlo.ttc", 1),
        ("C:/Windows/Fonts/consolab.ttf", 0),
        ("C:/Windows/Fonts/courbd.ttf", 0),
    ],
}

_FC_FAMILIES = {
    "sans": ["Liberation Sans", "Inter", "Roboto", "Noto Sans", "Helvetica", "Arial", "DejaVu Sans", "sans-serif"],
    "sans_bold": ["Liberation Sans:bold", "Inter:semibold", "Roboto:medium", "Noto Sans:bold",
                  "Helvetica:bold", "Arial:bold", "DejaVu Sans:bold", "sans-serif:bold"],
    "mono": ["DejaVu Sans Mono", "JetBrains Mono", "Liberation Mono", "Noto Sans Mono", "Menlo", "monospace"],
    "mono_bold": ["DejaVu Sans Mono:bold", "JetBrains Mono:bold", "Liberation Mono:bold",
                  "Menlo:bold", "monospace:bold"],
}

_ENV = {
    "sans": "LC_FONT_SANS",
    "sans_bold": "LC_FONT_SANS_BOLD",
    "mono": "LC_FONT_MONO",
    "mono_bold": "LC_FONT_MONO_BOLD",
}


def _loadable(path, index):
    try:
        ImageFont.truetype(path, 12, index=index)
        return True
    except (OSError, ValueError):
        return False


def _fc_match(pattern):
    if not shutil.which("fc-match"):
        return None
    try:
        out = subprocess.run(["fc-match", "-f", "%{file}", pattern],
                             capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    path = out.stdout.strip()
    return path if path and os.path.isfile(path) else None


@lru_cache(maxsize=None)
def resolve(role):
    """Return (path, index) for a font role, or None to use Pillow's default."""
    env = os.environ.get(_ENV[role])
    if env and os.path.isfile(env) and _loadable(env, 0):
        return env, 0
    for path, index in _CANDIDATES[role]:
        if os.path.isfile(path) and _loadable(path, index):
            return path, index
    for family in _FC_FAMILIES[role]:
        path = _fc_match(family)
        if path and _loadable(path, 0):
            return path, 0
    if role.endswith("_bold"):
        return resolve(role[: -len("_bold")])
    return None


@lru_cache(maxsize=None)
def get(role, size):
    """FreeType font for a role ("sans", "sans_bold", "mono", "mono_bold")."""
    found = resolve(role)
    size = max(1, int(round(size)))
    if found is not None:
        path, index = found
        return ImageFont.truetype(path, size, index=index)
    try:
        return ImageFont.load_default(size=size)  # Pillow >= 10.1 (Aileron)
    except TypeError:  # pragma: no cover - very old Pillow
        return ImageFont.load_default()


def describe():
    lines = []
    for role in ("sans", "sans_bold", "mono", "mono_bold"):
        found = resolve(role)
        lines.append(f"{role:>9}: {found[0] if found else 'Pillow built-in font'}")
    return "\n".join(lines)
