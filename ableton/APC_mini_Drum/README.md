# APC_mini_Drum — Live 12 Lite spike

Minimal custom control surface for the APC mini mk1. It only verifies that
Live 12 Lite loads a user remote script and receives the Drum Mode IPC:

- **CC 120 on channel 16** → Drum Mode handshake (`127` on, `0` off)
- **CC 121 on channel 16** → selected drum pad index (`0..15`)

It does **not** yet drive Drum Rack LEDs or replace the stock APC mini
behavior. That comes in the follow-up issues.

## Install

Copy this whole folder to:

```
C:\Users\<you>\Documents\Ableton\User Library\Remote Scripts\APC_mini_Drum
```

If Live 12 Lite does not list it after a restart, copy it to:

```
C:\ProgramData\Ableton\Live 12 Lite\Resources\MIDI Remote Scripts\APC_mini_Drum
```

Then restart Live and select:

- **Control Surface:** `APC_mini_Drum`
- **Input:** `monome APC MINI`
- **Output:** `monome APC MINI`

The stock `APC mini` control surface can remain selected in another slot for
normal clip/fader use during the spike; the minimal drum script does not send
LED or note feedback.

## Verify

Look in Live's log:

```
C:\Users\<you>\AppData\Roaming\Ableton\Live 12.4.16\Preferences\Log.txt
```

Expected on load:

```
APC_mini_Drum spike initialized
```

To generate the IPC without the drum Lua engine, upload the tiny test script
`scripts/ipc_test.lua` to the APC's RAM (no flash save):

```powershell
cd <repo>
python.exe probe\upload_lua_cdc.py --image build\ipc_test.luac --no-save
```

It sends CC 120 alternately `127/0` and CC 121 = `5` every 500 ms. The Live log
should show lines like:

```
APC_mini_Drum CC120=127
APC_mini_Drum CC121=5
APC_mini_Drum CC120=0
```

Power-cycle the APC afterwards to restore the flash Note Mode script.

## Notes

- This is a spike branch (`spike/apc-mini-drum-script`), not the final script.
- The final script will extend the stock `APC_mini` behavior and add the Drum
  Rack feedback/selection layers.
