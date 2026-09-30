"""Choreography of the whole trailer, in seconds.

This module is the single source of truth for timing: the visual scenes and
the procedural soundtrack both read from it, so sound effects always land on
the frame where the matching animation happens.
"""

# 1-3. Black open -> LC logo -> title card
LOGO_DRAW_START = 0.70
LOGO_DRAW_END = 1.70
LOGO_DOT = 1.78
TITLE_IN = 2.00
SUBTITLE_IN = 2.40

# 4-5. Logo glides into the header and the boot diagnostics run
HEADER_MOVE_START = 3.45
HEADER_MOVE_END = 4.25
DIAG_START = 4.40
DIAG_STEP = 0.46          # a new diagnostic line every DIAG_STEP seconds
DIAG_RESOLVE = 0.30       # line appears -> status resolves
DIAGNOSTICS = [
    # label           status        detail
    ("DISPLAY",       "ONLINE",     "DSI-1   7.0 IN   60 HZ"),
    ("TOUCH",         "ONLINE",     "GT911   10-POINT"),
    ("AUDIO",         "ONLINE",     "I2S   48 KHZ   STEREO"),
    ("ROTARY INPUT",  "ONLINE",     "T-ENCODER PRO   24 DET"),
    ("NETWORK",       "CONNECTED",  "WLAN0   5 GHZ   -48 DBM"),
    ("AGENT LINK",    "CONNECTED",  "TLS 1.3   RTT 38 MS"),
]
DIAG_TIMES = [DIAG_START + i * DIAG_STEP for i in range(len(DIAGNOSTICS))]
BOOT_COMPLETE = DIAG_TIMES[-1] + DIAG_RESOLVE + 0.30

# 6-7. Home interface, selection glides to CODEX, press
HOME_IN_START = 7.85
HOME_IN_END = 8.65
SELECT_MOVE_START = 9.55
SELECT_MOVE_END = 10.15
PRESS = 10.70

# 8-9. Codex: task prompt, then streamed code generation
CODEX_ZOOM_START = 10.90
CODEX_ZOOM_END = 11.60
TASK_LABEL = "TASK:"
TASK_TEXT = "BUILD SOMETHING"
TYPE_START = 11.85
TYPE_CPS = 16.0           # characters per second while typing the task
TYPE_END = TYPE_START + len(TASK_TEXT) / TYPE_CPS
PROMPT_DOCK_START = 13.10
PROMPT_DOCK_END = 13.65
CODE_START = 13.70
CODE_END = 16.55
BUILD_DONE = 16.70

# 10. CAD / robotics visualisation
CAD_EXPAND_START = 17.05
CAD_EXPAND_END = 17.80
CAD_ASSEMBLE_END = 18.90

# 11. Computer-vision camera
CAM_SWITCH_START = 21.55
CAM_SWITCH_END = 22.05
SEARCH_END = 22.95
LOCK_END = 23.45

# 12-13. End card and fade to black
OUTRO_START = 25.15
OUTRO_MORPH_END = 25.95
OUTRO_LOGO_IN = 25.70
OUTRO_TITLE_IN = 26.25
OUTRO_TAGLINE_IN = 26.70
FADE_OUT_START = 28.25
FADE_OUT_END = 28.95
END = 29.20               # total running time (seconds)
