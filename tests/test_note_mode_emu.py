"""Emulator test for Note Mode in scripts/drum_mode.lua.

Run from the repository root:

    uv run --frozen python tests/test_note_mode_emu.py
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
SEMIS = [0, 2, 4, 5, 7, 9, 11]

FAILS: list[str] = []


def check(cond: bool, msg: str) -> None:
    print(("  PASS " if cond else "  FAIL ") + msg)
    if not cond:
        FAILS.append(msg)


def note_at(x: int, y: int) -> int:
    row = 7 - y
    deg = row * 3 + x
    octave = deg // 7
    return 48 + octave * 12 + SEMIS[deg % 7]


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


def press(mcu: STM32F102Harness, buttons: set[tuple[int, int]], ms: float = 40) -> None:
    mcu.pressed_buttons = set(buttons)
    settle(mcu, int(ms / 0.5), 4000)


def release(mcu: STM32F102Harness, ms: float = 40) -> None:
    mcu.pressed_buttons.clear()
    settle(mcu, int(ms / 0.5), 4000)


def tap(mcu: STM32F102Harness, buttons: set[tuple[int, int]], ms: float = 100) -> None:
    press(mcu, buttons, ms)
    release(mcu, ms)


def boot_and_upload() -> STM32F102Harness:
    mcu = STM32F102Harness(FW.read_bytes())
    mcu.boot()
    mcu.usb_reset()
    mcu.usb_ep0_setup(bytes([0x80, 0x06, 0x00, 0x01, 0x00, 0x00, 0x12, 0x00]), expect_in=True)
    mcu.usb_ep0_setup(bytes([0x00, 0x09, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00]), expect_in=False)
    mcu.run_steps(80_000)
    image = compile_lua_source(LUA.read_text(encoding="utf-8"))
    print(f"compiled Lua: {len(image)} B")
    check(len(image) < 4096, f"Lua image must fit 4096 B, got {len(image)}")
    for pkt in build_upload_sysex_packets(image, save_to_flash=False):
        mcu.usb_ep_out(2, bytes(pkt))
        mcu.run_steps(40_000)
        mcu.usb_poll_cdc_in()
    settle(mcu, 1200)
    mcu.usb_poll_midi_in()
    mcu.usb_poll_cdc_in()
    return mcu


def expected_color(note: int) -> str:
    return "red" if note % 12 == 0 else "amber"


def main() -> int:
    mcu = boot_and_upload()

    # --- enter Note Mode ------------------------------------------------
    print("enter Note Mode")
    tap(mcu, {(10, 0), (9, 6)}, 120)
    words = midi_words(mcu)
    check(not any(cc == 120 for cc, _ in cc_msgs(words, 15)),
          f"Note Mode must not send a Drum CC, got {cc_msgs(words, 15)}")
    check(mcu.round_led_sinks != [15, 15, 15, 15], "Note Mode scene light should be on")
    settle(mcu, 800)

    print("base LED map")
    for y in range(8):
        for x in range(8):
            expected = expected_color(note_at(x, y))
            got = pad_color(mcu, x, y)
            check(got == expected, f"pad ({x},{y}) note {note_at(x,y)}: expected {expected}, got {got}")

    # --- every pad maps to the right note ------------------------------
    print("all 64 pad notes")
    for y in range(8):
        for x in range(8):
            expected = note_at(x, y)
            press(mcu, {(x, y)}, 120)
            words = midi_words(mcu)
            ch1 = note_msgs(words, 1)
            check(("on", expected, 100) in ch1,
                  f"pad ({x},{y}) expected ch2 note {expected}, got {ch1}")
            check(pad_color(mcu, x, y) == "green",
                  f"pad ({x},{y}) should be green while held, got {pad_color(mcu, x, y)}")
            release(mcu, 120)
            words = midi_words(mcu)
            ch1 = note_msgs(words, 1)
            check(any(k == "off" and n == expected for k, n, _ in ch1),
                  f"pad ({x},{y}) expected note off {expected}, got {ch1}")
            check(pad_color(mcu, x, y) == expected_color(expected),
                  f"pad ({x},{y}) should return to {expected_color(expected)}, got {pad_color(mcu, x, y)}")

    # --- duplicate pitch highlight and held-note counting --------------
    print("duplicate F3 highlight")
    f3 = [(x, y) for y in range(8) for x in range(8) if note_at(x, y) == 65]
    check(len(f3) == 3, f"expected three F3 pads, got {f3}")
    first, second = f3[0], f3[1]
    press(mcu, {first}, 60)
    words = midi_words(mcu)
    check(sum(1 for k, n, _ in note_msgs(words, 1) if k == "on" and n == 65) == 1,
          "first F3 should send exactly one note on")
    for xy in f3:
        check(pad_color(mcu, *xy) == "green", f"F3 pad {xy} should be green")

    press(mcu, {first, second}, 60)
    words = midi_words(mcu)
    check(not any(k == "on" and n == 65 for k, n, _ in note_msgs(words, 1)),
          "second F3 pad must not retrigger note 65")

    press(mcu, {first}, 60)
    words = midi_words(mcu)
    check(not any(k == "off" and n == 65 for k, n, _ in note_msgs(words, 1)),
          "releasing one F3 pad must not send note off while another is held")
    for xy in f3:
        check(pad_color(mcu, *xy) == "green", f"F3 pad {xy} should stay green")

    release(mcu, 60)
    words = midi_words(mcu)
    check(any(k == "off" and n == 65 for k, n, _ in note_msgs(words, 1)),
          "last F3 release should send note off 65")
    for xy in f3:
        check(pad_color(mcu, *xy) == "amber", f"F3 pad {xy} should return to yellow")

    # --- switch Note -> Drum -> Note -----------------------------------
    print("switch Note -> Drum -> Note")
    tap(mcu, {(10, 0), (9, 5)}, 120)
    words = midi_words(mcu)
    check((120, 127) in cc_msgs(words, 15), f"expected Drum enter CC120=127, got {cc_msgs(words, 15)}")
    check(mcu.round_led_sinks != [15, 15, 15, 15], "Drum Mode scene light should be on")

    tap(mcu, {(10, 0), (9, 6)}, 120)
    words = midi_words(mcu)
    check((120, 0) in cc_msgs(words, 15), f"expected Drum exit CC120=0, got {cc_msgs(words, 15)}")
    check(mcu.round_led_sinks != [15, 15, 15, 15], "Note Mode scene light should be on")

    # --- exit Note Mode -------------------------------------------------
    print("exit Note Mode")
    tap(mcu, {(10, 0), (9, 6)}, 120)
    words = midi_words(mcu)
    check((123, 0) in cc_msgs(words, 1), f"expected all-notes-off CC123 on ch2, got {cc_msgs(words, 1)}")
    check(pad_color(mcu, 0, 0) == "off", f"overlay should clear, got {pad_color(mcu, 0, 0)}")
    check(mcu.round_led_sinks == [15, 15, 15, 15], "Note Mode scene light should be off")

    # --- stock pass-through resumes ------------------------------------
    print("stock pass-through after Note Mode")
    press(mcu, {(0, 7)}, 120)
    words = midi_words(mcu)
    ch0 = note_msgs(words, 0)
    ch1 = note_msgs(words, 1)
    check(any(k == "on" and n == 0 for k, n, _ in ch0),
          f"expected stock ch1 note 0 after exit, got {ch0}")
    check(not ch1, f"expected no note-mode notes after exit, got {ch1}")
    release(mcu, 120)

    print()
    if FAILS:
        print(f"{len(FAILS)} failure(s):")
        for f in FAILS:
            print(" -", f)
        return 1
    print("all note-mode emulator checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
