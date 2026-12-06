# Drum and Note Mode for the APC mini mk1

Two performance modes for the APC mini mk1, built on Open APC Mini and
Ableton Live 12:

- **Drum Mode** turns the lower-left 4×4 into a 16-pad Drum Rack controller
  with loaded/selected LED feedback.
- **Note Mode** turns the full 8×8 into a scale-aware diatonic-4ths keyboard.

The device runs one Lua script for both modes. A companion Live remote script
handles Drum Rack feedback and sends the selected clip/Song scale to the
device. The scale transport requires a small custom firmware addition; the
bootloader is unchanged.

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

### Scene and stop buttons

Drum Mode consumes every side button, so scene launch, stop-all and stop-track
are unavailable until you exit. This is deliberate for v1: a pad or side press
must never launch a clip while Drum Mode is active. Restoring stop-all and
stop-track pass-through is tracked as a follow-up enhancement.

## Note Mode

Full 8×8 grid, **diatonic 4ths**, rooted at the bottom-left pad. Rows ascend by
a diatonic fourth (3 scale degrees); columns ascend scale degrees. All 64 pads
are in the selected scale.

- Bottom-left = the selected root, base MIDI `48 + root`
- Notes on **channel 2**, velocity **100**
- Root note is **red**
- Other scale notes are **yellow**
- Held notes are **green**
- Every pad with the same MIDI note lights green while that note is held

### Scale source

The host uses:

1. the **detail clip** (`song.view.detail_clip`) if it is a MIDI clip with
   Scale Mode and a heptatonic scale,
2. else the **highlighted clip slot**’s clip,
3. else **Song** `root_note` / `scale_intervals`,
4. else **C Major**.

If Scale Mode is off, or the scale is not heptatonic, Note Mode falls back to
**C Major**.

Example, C Major:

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

Selecting a D Major clip moves the same geometry to D: bottom-left becomes
**D2 (MIDI 50)**, top-right D6, and the root pads are D. Selecting D Minor
keeps D at the bottom-left but changes the intervals.

### Key-invariance caveat

For heptatonic scales, the 4ths geometry and the red/yellow root pattern are
**key-invariant**: the same physical pads are roots in every key. Only the
pitches and intervals change. The APC has no note labels, so different keys
can look identical.

Non-heptatonic scales (pentatonic, blues, etc.) currently fall back to
**C Major**; there is no true 5/6-note 4ths layout yet. A future visible key cue
should be a separate indicator, not a change to the 4ths geometry.

### Scale changes

When the scale changes while notes are held, the Lua sends all-notes-off on
channel 2, clears held-note counts, rebuilds the map, and redraws. The base
grid fills in over a few ticks (~0.3 s); presses are ignored until the map is
ready.

## Firmware requirement

Scale-aware Note Mode needs a bounded host→Lua parameter channel added to the
firmware. The application is at `0x08002000`; the bootloader at `0x08000000` is
unchanged.

Build and verify:

```bash
make all
make verify
```

The build produces `build/apc_mini_app.bin` / `.syx` (app-only, for the factory
bootloader).

Flash **only the app image**, preferably with the WebMIDI Uploader in Chrome
(`make serve-web`, then `http://localhost:8000`) or the CLI updater. Never
flash the `BOOTLOADER=0` standalone image; that writes at `0x08000000`.

### Rollback

Keep the known-good v1.0.2 app:

```bash
uv run bin_to_sysex probe/firmware/apc_mini_v1.0.2.bin build/apc_mini_v1.0.2.syx
```

If anything goes wrong, flash that image. The bootloader should remain
available because the app image is checksummed and the fault handler enters
DFU. After a firmware flash, re-flash the Drum+Note Lua image.

> **Current QA device:** custom firmware with the parameter channel is
> flashed. The combined Drum+Note Lua is in the Lua flash region.

## Install the device Lua

Compile and upload the combined Drum+Note image:

```bash
uv run --frozen lua_compiler scripts/drum_mode.lua -o build/drum_mode.luac
python probe\upload_lua_cdc.py --image build\drum_mode.luac
```

From WSL:

```bash
p=$(wslpath -w probe/upload_lua_cdc.py)
img=$(wslpath -w build/drum_mode.luac)
/mnt/c/Python313/python.exe -u "$p" --image "$img"
```

Omit `--save` / `--no-save` as appropriate. RAM-only uploads are lost on power
cycle; the combined image in flash persists.

## Install the remote script

Copy:

```
ableton/APC_mini_Drum/
```

to:

```
C:\Users\<you>\Documents\Ableton\User Library\Remote Scripts\APC_mini_Drum
```

Fallback if Live 12 Lite does not list it:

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
   script alias `APC mini Drum Input (monome APC MINI)`.
3. Channel **Ch. 10**, Monitor **In**.
4. **Select the Drum Rack track** — LED feedback follows the selected track.

### Note Mode

1. Put an instrument on a MIDI track.
2. Set **MIDI From** to the APC input, channel **Ch. 2**, Monitor **In**.

`All Ins` plus the relevant channel also works. Avoid **All Channels** unless
you want the APC’s normal channel-1 grid notes to play outside the modes.

## How it works

Drum Mode uses CC 120/112/113 on **channel 16**:

| CC | Value | Meaning |
| --- | --- | --- |
| 120 | 127 / 0 | Drum Mode enter / exit |
| 112 | 0–15 | Pad pressed; index bottom-left first |
| 113 | 0–15 | Pad released |

The host disables Session while Drum Mode is active and mirrors the Drum Rack
state. The Lua green overlay is left alone between CC 112 and CC 113.

### Scale parameters

The host polls the selected clip/Song scale and sends a bounded Lua parameter
frame over USB MIDI:

```
F0 7D 'L' 'U' 'A' 07 <addr> <value...> <xor> F7
```

- Writes only `mem[480..511]`; `addr` is 0–31.
- Values are 7-bit; `xor` covers `addr` and the values.
- The host commits atomically: `valid=0`, then `root/mask-lo/mask-hi`, then
  `valid=1`.
- `mem[480]` = root, `mem[481..482]` = 12-bit mask, `mem[483]` = valid.
- The Lua rebuilds its note map when the committed block changes.

Note Mode itself is device-side: the Lua owns the grid, notes, held-note
counts, and LED overlay. Session remains enabled; side buttons still work.

## Limitations

- Drum Mode LED feedback follows the **selected** track’s Drum Rack.
- Session is disabled in Drum Mode; scene launch and stop buttons are consumed
  until exit (v1 decision; stop-button pass-through is a follow-up).
- Note Mode is heptatonic and uses one range starting at the root. No
  scale/octave/layout controls yet.
- Non-heptatonic scales fall back to C Major.
- The 4ths geometry/root pattern is key-invariant; only pitches change.
- Note Mode highlights the **same MIDI note**, not the same pitch class in
  other octaves.
- Brief Drum Mode light blink on entry/Shift release is cosmetic.
- Note Mode base LEDs fill in over ~0.3 s; presses before the map is ready are
  ignored.
- Live 12 is tested; Live 11 is not verified.

## Tests

```bash
make verify
uv run --frozen python tests/test_drum_mode_emu.py
uv run --frozen python tests/test_note_mode_emu.py
python3 -m unittest tests.test_drum_feedback tests.test_drum_host_sim -v
```

The note emulator uses `build/apc_mini_app.bin` (the custom firmware with the
parameter command), so run `make all` first. The drum emulator uses the v1.0.2
firmware image.

## Troubleshooting

- **Shift+6/7 does nothing:** the APC is probably running an older Lua image.
  Re-upload `build/drum_mode.luac`.
- **Drum pads play but LEDs do not follow:** select the Drum Rack track, check
  the track channel is **10**, and confirm `APC_mini_Drum` is the control
  surface with the APC as input/output.
- **Note Mode makes no sound:** route the instrument track to the APC input on
  **Ch. 2** with Monitor **In**.
- **Scale does not change:** select the clip so it appears in Detail View;
  confirm Scale Mode is on and the scale is heptatonic. Non-heptatonic scales
  intentionally fall back to C Major.
- **Scale log:** the Live log prints `Scale root=N mask=0xNNN` when the host
  sends a new scale.
- **Note LEDs are blank for a moment:** the base map fills in over a few ticks;
  wait ~0.5 s after entry.
- **Stuck notes:** exiting Note Mode or changing scale sends all-notes-off on
  channel 2. If a note is still stuck after a crash/power loss, send All Notes
  Off or restart.
- **Live log:** `%APPDATA%\Ableton\Live 12.x\Preferences\Log.txt` contains
  remote-script errors and mode/scale messages.
