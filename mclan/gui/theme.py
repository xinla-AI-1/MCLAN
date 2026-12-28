"""深色工具软件主题：深灰蓝底 + 卡片 + 红石红高亮。"""
import tkinter as tk
from tkinter import font as tkfont

BG = "#11151c"
CARD = "#1b2230"
CARD_HI = "#222c3c"
BORDER = "#2c3648"
ACCENT = "#d6453c"
ACCENT_DARK = "#8f2f28"
TEXT = "#e7ecf3"
MUTED = "#8b98aa"
OK = "#57b98a"
WARN = "#e0a83b"
BAD = "#e06a5c"

MONO_CANDIDATES = ("Cascadia Mono", "Consolas", "DejaVu Sans Mono", "monospace")
UI_CANDIDATES = ("Microsoft YaHei UI", "WenQuanYi Micro Hei", "Segoe UI", "DejaVu Sans")


def pick(candidates) -> str:
    avail = set(tkfont.families())
    for c in candidates:
        if c in avail:
            return c
    return "TkDefaultFont"


def fonts(root: tk.Tk) -> dict:
    ui, mono = pick(UI_CANDIDATES), pick(MONO_CANDIDATES)
    return {
        "title": (ui, 17, "bold"),
        "sub": (ui, 9),
        "nav": (ui, 10),
        "h2": (ui, 12, "bold"),
        "body": (ui, 10),
        "small": (ui, 9),
        "mono": (mono, 9),
        "mono_big": (mono, 11, "bold"),
    }
