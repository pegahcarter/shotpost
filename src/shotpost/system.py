"""The programs shotpost runs, and how to install them on this computer."""

import shutil
import sys

PAGES = {"ffmpeg": "https://ffmpeg.org/download.html", "rclone": "https://rclone.org/install/"}
WINDOWS = {"ffmpeg": "Gyan.FFmpeg", "rclone": "Rclone.Rclone"}
LINUX = {"apt": "sudo apt install", "dnf": "sudo dnf install", "pacman": "sudo pacman -S"}


def how_to_install(program):
    """The command that installs program here, or the page that explains it."""
    if sys.platform == "win32":
        return f"run: winget install {WINDOWS[program]}, then open a new terminal"
    if sys.platform == "darwin":
        return f"run: brew install {program}" if shutil.which("brew") else f"see {PAGES[program]}"
    return next((f"run: {start} {program}" for tool, start in LINUX.items() if shutil.which(tool)), PAGES[program])
