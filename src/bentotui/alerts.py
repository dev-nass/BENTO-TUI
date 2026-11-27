"""Non-blocking desktop notification and gentle audio chime alerts."""

from __future__ import annotations

import math
import os
import shutil
import struct
import subprocess
import wave
from pathlib import Path


def _chime_path() -> Path:
    xdg_cache = os.environ.get("XDG_CACHE_HOME")
    base = Path(xdg_cache) if xdg_cache else Path.home() / ".cache"
    return base / "bentodoro-tui" / "chime.wav"


def ensure_chime_wav(path: Path | None = None) -> Path:
    """Synthesize a gentle two-note sine chime WAV if not already cached."""
    target = path or _chime_path()
    if target.exists() and target.stat().st_size > 100:
        return target

    target.parent.mkdir(parents=True, exist_ok=True)
    sample_rate = 22050
    notes = [(523.25, 0.18), (659.25, 0.30)]  # C5 -> E5 soft chime
    frames = bytearray()
    for freq, dur in notes:
        total = int(sample_rate * dur)
        for i in range(total):
            t = i / sample_rate
            attack = min(1.0, t / 0.015)
            decay = math.exp(-4.5 * t / dur)
            sample = int(0.22 * 32767 * attack * decay * math.sin(2.0 * math.pi * freq * t))
            frames.extend(struct.pack("<h", sample))

    with wave.open(str(target), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(frames))
    return target


def send_completion_alert(title: str, body: str, *, muted: bool = False) -> None:
    """Fire a desktop notification and optional soft audio chime without blocking."""
    if muted:
        return

    notify_bin = shutil.which("notify-send")
    if notify_bin:
        try:
            subprocess.Popen(
                [notify_bin, "-a", "Bentotui", title, body],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError:
            pass

    for player in ("pw-play", "paplay", "aplay"):
        player_bin = shutil.which(player)
        if player_bin:
            try:
                wav = ensure_chime_wav()
                subprocess.Popen(
                    [player_bin, str(wav)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            except OSError:
                pass
            break
