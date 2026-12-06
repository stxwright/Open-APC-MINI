# APC_mini_Drum

Custom Ableton control surface for the APC mini mk1. It keeps the stock APC
mini behavior and adds Drum Mode feedback from the selected track's Drum Rack.

Full setup, routing, pad map and troubleshooting:
[docs/drum-mode.md](../../docs/drum-mode.md).

## Note Mode

The on-device Lua script also provides a Note Mode on the full 8x8 grid:

- Shift+7 toggles Note Mode; Shift+6/7 switch directly between modes.
- **Diatonic 4ths**, scale-aware; bottom-left is the selected root.
- Source priority: detail clip → highlighted clip → Song → C Major.
- Heptatonic scales only; other scales fall back to C Major.
- Notes are sent on **channel 2**, velocity 100.
- Root is **red**, other scale notes **yellow**, held notes **green**.
- Every pad with the same MIDI note lights green while that note is held.
- The base grid fills in over a few ticks after entry; presses are consumed.

Scale sync requires the custom firmware parameter channel. See
[docs/drum-mode.md](../../docs/drum-mode.md) for build/flash/rollback.

Route an instrument track to the APC input on **Ch. 2**, Monitor **In**.

## Drum Mode

Entered/exited by the device Lua script via:

- **CC 120 on channel 16**: `127` enter, `0` exit
- **CC 112 on channel 16**: pressed drum pad index `0..15`
- **CC 113 on channel 16**: released drum pad index `0..15`

The host polls the selected track's Drum Rack about ten times a second while
Drum Mode is active, so replacing a rack or loading a sample refreshes the
LEDs without leaving and re-entering the mode. The pressed pad is left alone
between CC 112 and CC 113 so the Lua green press overlay stays visible; the
host repaints it on release.

Lower-left 4x4 only, bottom-left = Drum Rack pad 1:

| Pad state | LED |
|---|---|
| selected pad | red |
| pad has a chain/sample | amber |
| empty pad | off |
| pressed/held | green (Lua overlay) |

The Session component is disabled while Drum Mode is active for this
prototype, so scene launch/stop and clip-grid navigation are unavailable until
exit. Faders and the other mixer components remain active. The Shift+6 scene
button stays lit as the mode indicator; the other side LEDs are cleared.

## Install

Copy this folder to:

```
C:\Users\<you>\Documents\Ableton\User Library\Remote Scripts\APC_mini_Drum
```

If Live 12 Lite does not list it after a restart, use:

```
C:\ProgramData\Ableton\Live 12 Lite\Resources\MIDI Remote Scripts\APC_mini_Drum
```

Restart Live and select:

- **Control Surface:** `APC_mini_Drum`
- **Input/Output:** `monome APC MINI`

Set the Drum Rack track's **MIDI From** to `monome APC MINI`, **Ch. 10**,
Monitor **In**. Select the Drum Rack track so LED feedback follows it. `All
Ins` + **Ch. 10** also works; **All Channels** lets normal channel-1 grid
notes play the rack when Drum Mode is off.

## QA

1. Shift+6 on the APC enters Drum Mode; the lower-left 4x4 lights amber for
   loaded Drum Rack pads, red for the selected pad, off for empty pads.
2. Pressing a pad selects it (red follows).
3. Pressing a pad shows green while held; release reveals red/amber/off.
4. Shift+6 exits; clip LEDs and scene buttons return.
5. The APC flash currently contains the Drum Mode script. After a power
   cycle, press Shift+6 to re-enter Drum Mode.

## Tests

```bash
python3 -m unittest tests.test_drum_feedback tests.test_drum_host_sim -v
```

The device-side mapping/CC tests live in `tests/test_drum_mode_emu.py`.
