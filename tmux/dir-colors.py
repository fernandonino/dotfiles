#!/usr/bin/env python3
"""Status bar colors for tmux, so you can tell windows apart at a glance.

Usage: dir-colors.py <path> bg|fg
       dir-colors.py --set-pane <pane_id> <path>   (stores "bg=...,fg=..." in the pane's @bar_style)

The path is resolved through symlinks, then the first rule that matches wins:

  1. COLORS: overrides you pick by hand. A directory and everything under it
     gets the color. If several keys match, the longest one wins.
  2. ANCHORS: a group of directories that shares one color. Same matching rule.
  3. Hash: any other path gets a color derived from its location relative to
     $HOME (or its absolute path, outside $HOME). The same relative path gives
     the same color on every machine.

Keys may start with "~", so one entry works on macOS and Linux.

  bg -> the background color from the rules above
  fg -> white or black, whichever has the higher contrast with bg
"""

import colorsys
import hashlib
import os
import subprocess
import sys

# Overrides: pick the color for a specific directory (and everything under it).
COLORS = {
    "~/src/panorama": "#f15946",
    "~/src/panorama-api": "#e01a4f",
    "~/src/fern-fe": "#b8d5b8",
    "~/src/writing": "#00abe7",
    "~/src/lpulse": "#98ce00",
    "~/src/mistune-json": "#0081af",
}

# Anchors: one color for a group of directories.
ANCHORS = {
    "~/src/ios": "#989c99",
    "~/src/android": "#677a6d",
}

WHITE = (245, 245, 245)
BLACK = (17, 17, 17)

# Hashed colors use fixed saturation and lightness, so the white/black
# foreground picker keeps enough contrast whatever the hue.
HASH_SATURATION = 0.55
HASH_LIGHTNESS = 0.25


def normalize(path):
    return os.path.realpath(os.path.expanduser(path))


def is_under(path, base):
    return os.path.commonpath([path, base]) == base


def match(path, table):
    """Return the value of the longest key in table that contains path, or None."""
    best_base, best_value = None, None
    for key, value in table.items():
        base = normalize(key)
        if is_under(path, base) and (best_base is None or len(base) > len(best_base)):
            best_base, best_value = base, value
    return best_value


def relative_identity(path):
    """Path relative to $HOME, so the same layout hashes the same on every machine."""
    home = normalize("~")
    if is_under(path, home):
        return os.path.relpath(path, home)
    return path


def hashed_color(path):
    digest = hashlib.sha256(relative_identity(path).encode("utf-8")).digest()
    hue = int.from_bytes(digest[:4], "big") / 2**32
    rgb = colorsys.hls_to_rgb(hue, HASH_LIGHTNESS, HASH_SATURATION)
    return to_hex(tuple(round(c * 255) for c in rgb))


def lookup(path):
    """Return the background hex color for path."""
    path = normalize(path)
    color = match(path, COLORS)
    if color is None:
        color = match(path, ANCHORS)
    if color is None:
        color = hashed_color(path)
    return color


def parse_hex(value):
    value = value.lstrip("#")
    return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))


def _linear(channel):
    c = channel / 255
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def luminance(rgb):
    r, g, b = (_linear(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def foreground(bg):
    return max((WHITE, BLACK), key=lambda fg: contrast(fg, bg))


def to_hex(rgb):
    return "#%02x%02x%02x" % rgb


def set_pane_style(pane_id, path):
    """Store the status-bar style for this pane's directory in the pane's @bar_style option."""
    color = lookup(path)
    style = f"bg={color},fg={to_hex(foreground(parse_hex(color)))}"
    subprocess.run(
        ["tmux", "set-option", "-p", "-t", pane_id, "@bar_style", style], check=True
    )


if __name__ == "__main__":
    usage = "usage: dir-colors.py <path> bg|fg | --set-pane <pane_id> <path>"
    if len(sys.argv) == 4 and sys.argv[1] == "--set-pane":
        set_pane_style(sys.argv[2], sys.argv[3])
    elif len(sys.argv) == 3 and sys.argv[2] in ("bg", "fg"):
        path, role = sys.argv[1], sys.argv[2]
        color = lookup(path)
        if role == "bg":
            print(color)
        else:
            print(to_hex(foreground(parse_hex(color))))
    else:
        sys.exit(usage)
