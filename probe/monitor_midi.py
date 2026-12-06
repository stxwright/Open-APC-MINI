"""Log APC mini MIDI input events (notes, CC, SysEx) for parity checks.

Usage:
    python.exe monitor_midi.py 30

Runs for N seconds (default 30), prints each event, and writes a log under
probe/logs/.  Works alongside Ableton: WinMM/MMSystem allows multiple input
clients.
"""

from __future__ import annotations

import datetime as _dt
import sys
import time
from pathlib import Path

import pygame.midi

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def note_name(n: int) -> str:
    return f"{NOTE_NAMES[n % 12]}{n // 12 - 1}"


def find_input(prefix: str = "apc") -> int:
    needle = prefix.lower()
    for i in range(pygame.midi.get_count()):
        _interf, name, inp, _outp, _opened = pygame.midi.get_device_info(i)
        name_s = name.decode(errors="replace") if isinstance(name, bytes) else str(name)
        if needle in name_s.lower() and inp:
            return i
    raise RuntimeError(f"no MIDI input matching {prefix!r}")


def decode(data: list[int]) -> str:
    if not data:
        return ""
    status = data[0]
    if status == 0xF0 or (status & 0xF0) == 0xF0:
        return "SYSEX " + " ".join(f"{b:02X}" for b in data)
    kind = status & 0xF0
    ch = (status & 0x0F) + 1
    d1 = data[1] if len(data) > 1 else 0
    d2 = data[2] if len(data) > 2 else 0
    if kind == 0x90:
        if d2 == 0:
            return f"NOTE OFF ch={ch} note={d1:3d} {note_name(d1)}"
        return f"NOTE ON  ch={ch} note={d1:3d} {note_name(d1)} vel={d2}"
    if kind == 0x80:
        return f"NOTE OFF ch={ch} note={d1:3d} {note_name(d1)} vel={d2}"
    if kind == 0xB0:
        return f"CC       ch={ch} cc={d1:3d} val={d2}"
    if kind == 0xE0:
        val = (d2 << 7) | d1
        return f"PITCH    ch={ch} val={val}"
    return f"0x{status:02X} " + " ".join(f"{b:02X}" for b in data)


def main() -> int:
    seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 30.0
    pygame.midi.init()
    idx = find_input("apc")
    inp = pygame.midi.Input(idx)
    print(f"monitoring APC input {idx} for {seconds:.0f}s", flush=True)

    log_dir = Path(__file__).resolve().parent / "logs"
    log_dir.mkdir(exist_ok=True)
    stamp = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    log_path = log_dir / f"monitor_{stamp}.log"
    t0 = time.monotonic()
    with log_path.open("w", encoding="utf-8") as fh:
        fh.write(f"# APC MIDI monitor {_dt.datetime.now().isoformat()}\n")
        while time.monotonic() - t0 < seconds:
            if inp.poll():
                for ev in inp.read(64):
                    data = ev[0] if isinstance(ev[0], list) else ev
                    line = f"{(time.monotonic() - t0):7.3f}  {decode(data)}"
                    print(line, flush=True)
                    fh.write(line + "\n")
                    fh.flush()
            else:
                time.sleep(0.002)
    inp.close()
    pygame.midi.quit()
    print(f"wrote {log_path}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
