-- Drum Mode for the APC mini mk1 (Open APC Mini Lua VM)
--
-- Shift + 6th right-column button toggles Drum Mode.
-- Shift + 7th is reserved for Note Mode and is consumed/no-op here.
--
-- Active area: lower-left 4x4 only.
--   bottom-left = note 36, left->right/bottom->top through 51
--   channel 10, velocity 100
-- All other grid pads are consumed.
--
-- IPC to the Ableton remote script:
--   CC 120 on channel 16: 127 enter, 0 exit
--   CC 112 on channel 16: pressed pad index 0..15
--   CC 113 on channel 16: released pad index 0..15
--
-- LED: green overlay on press, cleared on release. The host remote script
-- owns the underlying amber (loaded), red (selected), off (empty) LEDs and
-- holds off the pressed pad until CC 113 arrives so the green stays visible.

function init()
    drum = 0
    for i = 0, 15 do
        mem[i] = 0
    end
    -- Re-announce the mode twice a second so a freshly started or reloaded
    -- Ableton remote script can resynchronise to the device's actual state.
    set_tempo(500)
end

function on_tick(step)
    if drum == 1 then
        cc(15, 120, 127)
    else
        cc(15, 120, 0)
    end
end

function on_button(group, index, z)
    if group == 2 and index == 5 then
        if z == 1 and shift() == 1 then
            drum = 1 - drum
            if drum == 1 then
                led_all(0)
                -- Clear the bottom-row and right-column buttons too; the stock
                -- Session component leaves navigation/mode LEDs lit.
                for x = 0, 7 do
                    led(x, 8, 0)
                end
                for y = 0, 7 do
                    led(8, y, 0)
                end
                -- Keep the Shift+6 scene button lit while Drum Mode is on.
                led(8, 5, 1)
                cc(15, 120, 127)
            else
                for i = 0, 15 do
                    if mem[i] == 1 then
                        note_off(9, 36 + i)
                        mem[i] = 0
                    end
                end
                cc(9, 123, 0)
                led_all(0)
                for x = 0, 7 do
                    led(x, 8, 0)
                end
                for y = 0, 7 do
                    led(8, y, 0)
                end
                cc(15, 120, 0)
            end
        end
        if shift() == 1 or drum == 1 then
            return 1
        end
        return 0
    end

    if group == 2 and index == 6 then
        if shift() == 1 or drum == 1 then
            return 1
        end
        return 0
    end

    return 0
end

function on_grid(x, y, z)
    if drum == 0 then
        return 0
    end

    if x < 4 and y >= 4 then
        i = (7 - y) * 4 + x
        if z == 1 then
            note_on(9, 36 + i, 100)
            mem[i] = 1
            cc(15, 112, i)
            led(x, y, 1)
        else
            if mem[i] == 1 then
                note_off(9, 36 + i)
                mem[i] = 0
            end
            led(x, y, 0)
            cc(15, 113, i)
        end
    end

    return 1
end
