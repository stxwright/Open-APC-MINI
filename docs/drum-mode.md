# Drum Mode for the APC mini mk1

Drum Mode turns the APC mini's lower-left 4×4 into a 16-pad Drum Rack
controller while keeping the rest of the controller available for normal
Ableton use outside the mode.

It has two parts:

- `scripts/drum_mode.lua` — on-device Lua that owns the gesture, the pad
  notes, and the green press overlay.
- `ableton/APC_mini_Drum/` — a Live remote script that disables Session while
  the mode is active and mirrors the Drum Rack's loaded/selected state to the
  pad LEDs.

The target setup is an APC mini mk1 running Open APC Mini firmware v1.0.2 and
Ableton Live 12.

## Pad map

Only the lower-left 4×4 is active. Pads are addressed bottom-to-top,
left-to-right:

| Row (from bottom) | Columns 1–4   |
| ----------------- | ------------- |
| 4 (top)           | 48, 49, 50, 51 |
| 3                 | 44, 45, 46, 47 |
| 2                 | 40, 41, 42, 43 |
| 1 (bottom)        | 36, 37, 38, 39 |

- MIDI notes **36–51**, channel **10**, velocity **100**.
- Bottom-left = note 36 (C1 in Live's default note naming).
- Top-right of the block = note 51 (D#3).
- Every pad outside the block is consumed and does nothing in Drum Mode.

## Gestures

| Gesture | Action |
| --- | --- |
| **Shift + 6th scene button** (3rd from the bottom on the right) | Toggle Drum Mode |
| **Shift + 7th scene button** | Reserved for Note Mode; currently a no-op |

The 6th scene button stays lit while Drum Mode is active. On entry there can
be a brief blink while the stock Shift repaint is overridden.

## LED language

| State | LED |
| --- | --- |
| Pad has a chain/sample in the Drum Rack | amber |
| Pad is the selected Drum Rack pad | red |
| Empty pad | off |
| Pad is being pressed | green (Lua overlay) |

Selected wins over loaded, so a selected pad is red even when it has a sample.
Pressing a loaded or selected pad shows green while held, then returns to
red/amber/off on release.

## Install the device script

Compile the Lua image:

```bash
uv run --frozen lua_compiler scripts/drum_mode.lua -o build/drum_mode.luac
```

Upload it. The Windows CDC uploader auto-detects the APC's serial port:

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

> **Flash contents:** uploading with save replaces the script in flash. The
> QA device for this project currently has Drum Mode flashed, so a power cycle
> keeps Drum Mode; press Shift+6 after boot to re-enter it. If your APC still
> has a different script in flash, the same upload replaces it.
>
> To restore the Note Mode script instead, check out the `note-mode` branch
> and flash its image (this overwrites the Drum Mode flash):
>
> ```bash
> git checkout note-mode
> python probe\upload_lua_cdc.py --image scripts\note_mode.luac
> git checkout main
> ```

## Install the remote script

Copy the folder:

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

1. Put a Drum Rack on a MIDI track.
2. Set the track's **MIDI From** to the APC input — either `monome APC MINI`
   or the script alias shown as `APC mini Drum Input (monome APC MINI)`.
3. Set the channel to **Ch. 10**.
4. Set **Monitor** to **In**.
5. **Select the Drum Rack's track** — LED feedback follows the selected
   track's Drum Rack.

`All Ins` + **Ch. 10** also works if no other controller sends on channel 10.
Avoid **All Channels** unless you want the APC's normal channel-1 grid notes
to play the Drum Rack when Drum Mode is off.

## How it works

The device sends a small IPC protocol on **channel 16**:

| CC | Value | Meaning |
| --- | --- | --- |
| 120 | 127 / 0 | Drum Mode enter / exit |
| 112 | 0–15 | Pad pressed; index is bottom-left first |
| 113 | 0–15 | Pad released |

The host polls the selected track's Drum Rack about ten times a second and
sends LED updates only when a pad's state changes. The Lua writes the green
press overlay directly; the host ignores the held pad between CC 112 and
CC 113 so the overlay survives, then repaints it on release.

The Session component is disabled while Drum Mode is active, so clip launch,
scene launch, stop-all and clip navigation are unavailable until exit. Faders
and the other mixer components remain active.

## Limitations

- The Drum Rack must be on the **selected** track for LED feedback.
- Session is disabled during Drum Mode; scene/stop behaviour is still an open
  decision.
- No banking: only Drum Rack pads 36–51 are mirrored.
- The mode-light blink on entry/Shift release is cosmetic.
- Live 12 is the tested host; Live 11 is not verified.

## Tests

```bash
uv run --frozen python tests/test_drum_mode_emu.py
python3 -m unittest tests.test_drum_feedback tests.test_drum_host_sim -v
```

The emulator boots firmware v1.0.2 and runs the Lua image; the host tests run
the remote script against fake Live LOM objects and fake LED elements.

## Troubleshooting

- **Shift+6 does nothing / no mode light:** the APC is probably running the
  flash Note Mode script. Re-upload `build/drum_mode.luac`.
- **Pads play but LEDs do not follow the rack:** select the Drum Rack track,
  confirm the track's MIDI channel is **10**, and confirm `APC_mini_Drum` is
  the selected control surface with the APC as its input/output.
- **Pads do not play:** check the Drum Rack track's **Monitor In** and
  **Ch. 10** routing.
- **Live log:** `%APPDATA%\Ableton\Live 12.x\Preferences\Log.txt` contains
  remote-script errors and `Drum Mode ON/OFF` messages.
