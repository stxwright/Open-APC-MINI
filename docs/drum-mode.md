# Drum and Note Mode for the APC mini mk1

Two performance modes for the APC mini mk1, built on the Open APC Mini firmware
and Ableton Live 12:

- **Drum Mode** turns the lower-left 4×4 into a 16-pad Drum Rack controller
  with loaded/selected LED feedback.
- **Note Mode** turns the full 8×8 into a diatonic-4ths C Major keyboard.

The device runs one Lua script for both modes; a companion Live remote script
handles Drum Rack feedback and Session gating.

## Gestures

| Gesture | Action |
| --- | --- |
| **Shift + 6th scene button** (3rd from the bottom on the right) | Toggle Drum Mode |
| **Shift + 7th scene button** | Toggle Note Mode |

The modes are mutually exclusive. Pressing the other mode’s gesture switches
directly. The active mode’s scene button stays lit; the other mode’s light is
cleared.

Drum Mode also clears the remaining side LEDs. Note Mode leaves the side
buttons active for scene/clip control. In both modes, grid presses are
consumed by the Lua script and cannot launch clips.

## Drum Mode

Lower-left 4×4 only, bottom-left = Drum Rack pad 1:

| Pad state | LED |
| --- | --- |
| Pad has a chain/sample | amber |
| Selected Drum Rack pad | red |
| Empty pad | off |
| Pressed | green (Lua overlay) |

Selected wins over loaded. Pressing a pad shows green while held, then returns
to red/amber/off on release. The host polls the selected track’s Drum Rack
about ten times a second, but only sends MIDI when a pad’s state changes.

Pad map:

| Row (from bottom) | Columns 1–4 |
| --- | --- |
| 4 (top) | 48, 49, 50, 51 |
| 3 | 44, 45, 46, 47 |
| 2 | 40, 41, 42, 43 |
| 1 (bottom) | 36, 37, 38, 39 |

Notes **36–51**, channel **10**, velocity **100**. Pads outside the block are
inert in Drum Mode.

## Note Mode

Full 8×8 grid, fixed **diatonic 4ths in C Major**. Rows ascend by a diatonic
fourth (C → F → B → E → A → D → G → C); columns ascend scale degrees. All 64
pads are in C Major.

- Bottom-left = **C2 (MIDI 48)**
- Notes on **channel 2**, velocity **100**
- Root C is **red**
- Other scale notes are **yellow**
- Held notes are **green**
- Every pad with the same MIDI note lights green while that note is held
  (for example, all three F3 pads)

```
       1  2  3  4  5  6  7  8
Top    C5 D5 E5 F5 G5 A5 B5 C6
       G4 A4 B4 C5 D5 E5 F5 G5
       D4 E4 F4 G4 A4 B4 C5 D5
       A3 B3 C4 D4 E4 F4 G4 A4
       E3 F3 G3 A3 B3 C4 D4 E4
       B2 C3 D3 E3 F3 G3 A3 B3
       F2 G2 A2 B2 C3 D3 E3 F3
Bottom C2 D2 E2 F2 G2 A2 B2 C3
```

The base grid fills in over a few ticks (~0.3 s) after entry. Presses are
ignored until the note map is ready. Held-note counts prevent duplicate
note-ons/offs when the same pitch appears on multiple pads. Exiting Note Mode
sends all-notes-off on channel 2 and restores the clip LEDs underneath.

## Install the device script

Compile the Lua image (contains both modes):

```bash
uv run --frozen lua_compiler scripts/drum_mode.lua -o build/drum_mode.luac
```

Upload it. The Windows CDC uploader auto-detects the APC’s serial port:

```powershell
python probe\upload_lua_cdc.py --image build\drum_mode.luac
```

From WSL:

```bash
p=$(wslpath -w probe/upload_lua_cdc.py)
img=$(wslpath -w build/drum_mode.luac)
/mnt/c/Python313/python.exe -u "$p" --image "$img"
```

Omit `--no-save` to persist the script in flash. Add `--no-save` for a
RAM-only test. The `lua_compiler` CLI can also upload directly with
`--upload` (add `--save` to persist).

> **Flash contents:** uploading with save replaces the script in flash. The QA
> device for this project has the combined Drum + Note image flashed, so a
> power cycle keeps both modes; press Shift+6 or Shift+7 after boot.
>
> To restore the Note Mode-only script instead, check out the `note-mode`
> branch and flash its image (this overwrites the combined flash):
>
> ```bash
> git checkout note-mode
> python probe\upload_lua_cdc.py --image scripts\note_mode.luac
> git checkout main
> ```

## Install the remote script

Copy:

```
ableton/APC_mini_Drum/
```

to:

```
C:\Users\<you>\Documents\Ableton\User Library\Remote Scripts\APC_mini_Drum
```

If Live 12 Lite does not list it after a restart, use the fallback:

```
C:\ProgramData\Ableton\Live 12 Lite\Resources\MIDI Remote Scripts\APC_mini_Drum
```

Restart Live and select:

- **Control Surface:** `APC_mini_Drum`
- **Input:** `monome APC MINI`
- **Output:** `monome APC MINI`

## Ableton routing

### Drum Mode

1. Put a Drum Rack on a MIDI track.
2. Set the track’s **MIDI From** to the APC input — `monome APC MINI` or the
   script alias shown as `APC mini Drum Input (monome APC MINI)`.
3. Channel **Ch. 10**, Monitor **In**.
4. **Select the Drum Rack track** — LED feedback follows the selected track’s
   Drum Rack.

### Note Mode

1. Put an instrument on a MIDI track.
2. Set **MIDI From** to the APC input, channel **Ch. 2**, Monitor **In**.

`All Ins` plus the relevant channel also works if no other controller sends on
that channel. Avoid **All Channels** unless you want the APC’s normal
channel-1 grid notes to play the instrument/rack outside the modes.

## How it works

Drum Mode uses a small IPC protocol on **channel 16**:

| CC | Value | Meaning |
| --- | --- | --- |
| 120 | 127 / 0 | Drum Mode enter / exit |
| 112 | 0–15 | Pad pressed; index bottom-left first |
| 113 | 0–15 | Pad released |

The host disables Session while Drum Mode is active, mirrors the Drum Rack
state, and leaves the pressed pad alone between CC 112 and CC 113 so the Lua
green overlay survives.

Note Mode is device-side only: the Lua owns the full grid, sends notes on
channel 2, tracks held-note counts, and draws the red/yellow/green overlay.
Session remains enabled, so side buttons still work; grid presses are consumed.

## Limitations

- Drum Mode LED feedback follows the **selected** track’s Drum Rack.
- Session is disabled during Drum Mode; scene/stop behaviour is still an open
  decision.
- Note Mode is fixed to C Major, diatonic 4ths, and one octave range
  (C2–C6). No scale/octave/layout controls yet.
- Note Mode highlights the **same MIDI note**; it does not light the same pitch
  class in other octaves.
- Brief Drum Mode light blink on entry/Shift release is cosmetic.
- Note Mode base LEDs fill in over ~0.3 s; presses before the map is ready are
  ignored.
- Live 12 is tested; Live 11 is not verified.

## Tests

```bash
uv run --frozen python tests/test_drum_mode_emu.py
uv run --frozen python tests/test_note_mode_emu.py
python3 -m unittest tests.test_drum_feedback tests.test_drum_host_sim -v
```

The emulator boots firmware v1.0.2 and runs the Lua image. The host tests run
the remote script against fake Live LOM objects and fake LED elements.

## Troubleshooting

- **Shift+6/7 does nothing:** the APC is probably running the flash Note Mode
  script or an older image. Re-upload `build/drum_mode.luac`.
- **Drum pads play but LEDs do not follow:** select the Drum Rack track, check
  the track channel is **10**, and confirm `APC_mini_Drum` is the control
  surface with the APC as input/output.
- **Note Mode makes no sound:** route the instrument track to the APC input on
  **Ch. 2** with Monitor **In**.
- **Note LEDs are blank for a moment:** the base map fills in over a few ticks;
  wait ~0.5 s after entry.
- **Stuck notes:** exiting Note Mode sends all-notes-off on channel 2. If a
  note is still stuck after a crash or power loss, send All Notes Off or
  restart the device.
- **Live log:** `%APPDATA%\Ableton\Live 12.x\Preferences\Log.txt` contains
  remote-script errors and `Drum Mode ON/OFF` messages.
