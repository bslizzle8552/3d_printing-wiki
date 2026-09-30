"""Global render settings, paths and the colour palette."""

from pathlib import Path

WIDTH = 1920
HEIGHT = 1080
FPS = 30

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = PROJECT_ROOT / "output"
OUTPUT_FILE = OUTPUT_DIR / "lazy_cyberdeck_boot.mp4"

# Safe area: nothing important is drawn closer than this to the frame edge.
SAFE_MARGIN = 48

# --------------------------------------------------------------------------
# Palette: near-black / charcoal surfaces, white type, restrained green.
# --------------------------------------------------------------------------
BG = (7, 8, 9)
BG_PANEL = (14, 16, 18)
BG_RAISED = (20, 23, 26)
BG_HOVER = (26, 30, 33)

LINE_FAINT = (30, 34, 37)
LINE_DIM = (48, 53, 57)
LINE = (78, 84, 89)

TEXT_FAINT = (84, 90, 95)
TEXT_DIM = (130, 136, 141)
TEXT_SOFT = (184, 189, 192)
TEXT = (232, 235, 236)
WHITE = (246, 248, 248)

GREEN = (94, 226, 142)
GREEN_SOFT = (70, 170, 108)
GREEN_DIM = (34, 86, 56)
GREEN_DEEP = (14, 38, 25)

REC_RED = (214, 72, 64)   # used only for the tiny camera REC dot
