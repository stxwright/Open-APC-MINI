"""Emulator test for scripts/drum_mode.lua against the v1.0.2 firmware.

Run from the repository root:

    uv run --frozen python tests/test_drum_mode_emu.py
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from tools.lua_compiler import build_upload_sysex_packets, compile_lua_source  # noqa: E402
from tools.validate_fw import STM32F102Harness, VEC_SYSTICK  # noqa: E402

FW = REPO / "probe" / "firmware" / "apc_mini_v1.0.2.bin"
LUA = REPO / "scripts" / "drum_mode.lua"

RED_ROW = [0x00, 0x01, 0x04, 0x05, 0x08, 0x09, 0x0C, 0x0D]
GREEN_ROW = [0x02, 0x03, 0x06, 0x07, 0x0A, 0x0B, 0x0E, 0x0F]

FAILS: list[str] = []


def check(cond: bool, msg: str) -> None:
    print(("  PASS " if cond else "  FAIL ") + msg)
    if not cond:
        FAILS.append(msg)


def pad_color(mcu: STM32F102Harness, x: int, y: int) -> str:
    if mcu.tm_display is None:
        return "?"
    red = (mcu.tm_display[RED_ROW[y]] >> x) & 1
    green = (mcu.tm_display[GREEN_ROW[y]] >> x) & 1
    if red and green:
        return "amber"
    if red:
        return "red"
    if green:
        return "green"
    return "off"


def midi_words(mcu: STM32F102Harness) -> list[bytes]:
    return [
        pkt[i : i + 4]
        for pkt in mcu.usb_poll_midi_in()
        for i in range(0, len(pkt), 4)
        if pkt[i] != 0
    ]


def note_msgs(words: list[bytes], channel: int) -> list[tuple[str, int, int]]:
    out = []
    on_status = 0x90 | channel
    off_status = 0x80 | channel
    for w in words:
        if w[0] in (0x08, 0x09) and w[1] in (on_status, off_status):
            kind = "on" if w[1] == on_status and w[3] != 0 else "off"
            out.append((kind, w[2], w[3]))
    return out


def cc_msgs(words: list[bytes], channel: int) -> list[tuple[int, int]]:
    out = []
    status = 0xB0 | channel
    for w in words:
        if w[0] == 0x0B and w[1] == status:
            out.append((w[2], w[3]))
    return out


def settle(mcu: STM32F102Harness, ticks: int, steps: int = 3000) -> None:
    for _ in range(ticks):
        mcu.call_isr(VEC_SYSTICK)
        mcu.run_steps(steps)


def press(mcu: STM32F102Harness, buttons: set[tuple[int, int]], ms: float = 100) -> None:
    mcu.pressed_buttons = set(buttons)
    settle(mcu, int(ms / 0.5), 4000)


def release(mcu: STM32F102Harness, ms: float = 100) -> None:
    mcu.pressed_buttons.clear()
    settle(mcu, int(ms / 0.5), 4000)


def tap(mcu: STM32F102Harness, buttons: set[tuple[int, int]], ms: float = 100) -> None:
    press(mcu, buttons, ms)
    release(mcu)


def main() -> int:
    app = FW.read_bytes()
    mcu = STM32F102Harness(app)
    mcu.boot()
    mcu.usb_reset()
    mcu.usb_ep0_setup(bytes([0x80, 0x06, 0x00, 0x01, 0x00, 0x00, 0x12, 0x00]), expect_in=True)
    mcu.usb_ep0_setup(bytes([0x00, 0x09, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00]), expect_in=False)
    mcu.run_steps(80_000)

    image = compile_lua_source(LUA.read_text(encoding="utf-8"))
    print(f"compiled Lua: {len(image)} B")
    for pkt in build_upload_sysex_packets(image, save_to_flash=False):
        mcu.usb_ep_out(2, bytes(pkt))
        mcu.run_steps(40_000)
        mcu.usb_poll_cdc_in()
    settle(mcu, 20)
    mcu.usb_poll_midi_in()
    mcu.usb_poll_cdc_in()

    # --- enter Drum Mode: Shift + Scene 6 ------------------------------
    print("enter Drum Mode")
    tap(mcu, {(10, 0), (9, 5)}, 120)
    words = midi_words(mcu)
    check((120, 127) in cc_msgs(words, 15), f"expected CC120=127, got {cc_msgs(words, 15)}")
    check(not any(n == 87 for _, n, _ in note_msgs(words, 0)),
          "Scene 6 stock note should be consumed")
    check(pad_color(mcu, 0, 7) == "off", f"idle drum pad should be off, got {pad_color(mcu, 0, 7)}")
    check(mcu.round_led_sinks != [15, 15, 15, 15], "Shift+6 mode light should be on")

    # --- all 16 pads ---------------------------------------------------
    print("play all 16 drum pads")
    for i in range(16):
        x = i % 4
        y = 7 - (i // 4)
        press(mcu, {(x, y)}, 100)
        words = midi_words(mcu)
        ch9 = note_msgs(words, 9)
        ccs = cc_msgs(words, 15)
        ch0 = note_msgs(words, 0)
        check(("on", 36 + i, 100) in ch9,
              f"pad {i} (x={x},y={y}) expected ch10 note {36 + i}, got {ch9}")
        check((112, i) in ccs, f"pad {i} expected CC112={i}, got {ccs}")
        check(not any(n == 36 + i for _, n, _ in ch0),
              f"pad {i} leaked stock channel-1 note {36 + i}")
        check(pad_color(mcu, x, y) == "green",
              f"pad {i} should be green, got {pad_color(mcu, x, y)}")
        release(mcu, 100)
        words = midi_words(mcu)
        ch9 = note_msgs(words, 9)
        ccs = cc_msgs(words, 15)
        check(any(k == "off" and n == 36 + i for k, n, _ in ch9),
              f"pad {i} expected note off {36 + i}, got {ch9}")
        check((113, i) in ccs, f"pad {i} expected CC113={i} on release, got {ccs}")
        check(pad_color(mcu, x, y) == "off",
              f"pad {i} should clear after release, got {pad_color(mcu, x, y)}")

    # --- non-playable pads are consumed --------------------------------
    print("non-playable quadrants")
    for x, y in ((4, 7), (0, 3), (7, 0)):
        press(mcu, {(x, y)}, 100)
        words = midi_words(mcu)
        check(not note_msgs(words, 9) and not note_msgs(words, 0),
              f"pad ({x},{y}) should send no notes, got {note_msgs(words, 9)} / {note_msgs(words, 0)}")
        release(mcu, 100)

    # --- Shift+7 switches to Note Mode; Shift+6 switches back -----------
    print("switch Drum -> Note -> Drum")
    tap(mcu, {(10, 0), (9, 6)}, 120)
    words = midi_words(mcu)
    check((120, 0) in cc_msgs(words, 15), f"expected CC120=0 leaving Drum, got {cc_msgs(words, 15)}")
    check(not note_msgs(words, 9), f"Note Mode must not send drum notes, got {note_msgs(words, 9)}")
    check(mcu.round_led_sinks != [15, 15, 15, 15], "Note Mode light should be on")

    tap(mcu, {(10, 0), (9, 5)}, 120)
    words = midi_words(mcu)
    check((120, 127) in cc_msgs(words, 15), f"expected CC120=127 returning to Drum, got {cc_msgs(words, 15)}")
    check(mcu.round_led_sinks != [15, 15, 15, 15], "Drum Mode light should be on")

    # --- exit Drum Mode -------------------------------------------------
    print("exit Drum Mode")
    tap(mcu, {(10, 0), (9, 5)}, 120)
    words = midi_words(mcu)
    ccs = cc_msgs(words, 15)
    check((120, 0) in ccs, f"expected CC120=0, got {ccs}")
    check((123, 0) in cc_msgs(words, 9), f"expected all-notes-off CC123, got {cc_msgs(words, 9)}")
    check(pad_color(mcu, 0, 7) == "off", f"overlay should clear, got {pad_color(mcu, 0, 7)}")
    check(mcu.round_led_sinks == [15, 15, 15, 15], "Shift+6 mode light should be off")

    # --- stock pass-through resumes ------------------------------------
    print("stock pass-through after exit")
    press(mcu, {(0, 7)}, 120)
    words = midi_words(mcu)
    ch0 = note_msgs(words, 0)
    ch9 = note_msgs(words, 9)
    check(any(k == "on" and n == 0 for k, n, _ in ch0),
          f"expected stock ch1 note 0 after exit, got {ch0}")
    check(not ch9, f"expected no drum notes after exit, got {ch9}")
    release(mcu, 120)

    print()
    if FAILS:
        print(f"{len(FAILS)} failure(s):")
        for f in FAILS:
            print(" -", f)
        return 1
    print("all drum-mode emulator checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
