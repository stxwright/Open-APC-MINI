-- Drum Mode and Note Mode for the APC mini mk1 (Open APC Mini Lua VM)
--
-- Shift + 6th scene button toggles Drum Mode.
-- Shift + 7th scene button toggles Note Mode.
-- The modes are mutually exclusive; Shift+6/7 switch directly.
--
-- Drum Mode: lower-left 4x4, notes 36..51 on channel 10, velocity 100.
-- Note Mode: full 8x8, diatonic 4ths in C Major, notes on channel 2.
--   Bottom-left = C2 (MIDI 48). Rows ascend by a diatonic fourth:
--   C F B E A D G C. Columns ascend scale degrees.
--   Root C is red, other scale notes yellow, held note green. Every pad
--   with the same MIDI note is green while that note is held.
--
-- IPC to the Ableton remote script (Drum Mode only):
--   CC 120 on channel 16: 127 enter, 0 exit
--   CC 112 on channel 16: pressed pad index 0..15
--   CC 113 on channel 16: released pad index 0..15

function init()
    drum = 0
    note = 0
    tick = 0
    map_y = 0
    map_x = 0
    map_ready = 0
    zero_idx = 48
    draw_y = 0
    draw_x = 0
    drawing = 0
    for i = 0, 15 do
        mem[i] = 0
    end
    -- C Major semitone offsets by scale degree.
    mem[24] = 0
    mem[25] = 2
    mem[26] = 4
    mem[27] = 5
    mem[28] = 7
    mem[29] = 9
    mem[30] = 11
end

function on_tick(step)
    tick = tick + 1

    -- Build the Note Mode pad -> note table a few pads per tick. init() has
    -- a small opcode budget, so this work belongs here where the VM yields.
    if map_ready == 0 then
        count = 0
        while count < 16 and map_y < 8 do
            row = 7 - map_y
            deg = row * 3 + map_x
            oct = 0
            while deg >= 7 do
                deg = deg - 7
                oct = oct + 1
            end
            mem[64 + map_y * 8 + map_x] = 48 + oct * 12 + mem[24 + deg]
            map_x = map_x + 1
            if map_x == 8 then
                map_x = 0
                map_y = map_y + 1
            end
            count = count + 1
        end
        count = 0
        while zero_idx < 97 and count < 8 do
            mem[128 + zero_idx] = 0
            zero_idx = zero_idx + 1
            count = count + 1
        end
        if map_y == 8 and zero_idx >= 97 then
            map_ready = 1
        end
    end

    -- Draw the Note Mode base colours a few pads per tick.
    if note == 1 and drawing == 1 and map_ready == 1 then
        count = 0
        while count < 16 and draw_y < 8 do
            noteval = mem[64 + draw_y * 8 + draw_x]
            if mem[128 + noteval] > 0 then
                led(draw_x, draw_y, 1)
            elseif (noteval % 12) == 0 then
                led(draw_x, draw_y, 11)
            else
                led(draw_x, draw_y, 6)
            end
            draw_x = draw_x + 1
            if draw_x == 8 then
                draw_x = 0
                draw_y = draw_y + 1
            end
            count = count + 1
        end
        if draw_y == 8 then
            drawing = 0
        end
    end

    -- Keep the Note Mode scene button lit and the Drum Mode light off if the
    -- stock Session repaints the scene row.
    if note == 1 and (tick % 10) == 0 then
        led(8, 5, 0)
        led(8, 6, 1)
    end
end

function on_button(group, index, z)
    if group == 2 and (index == 5 or index == 6) then
        if z == 1 and shift() == 1 then
            if index == 5 then
                if drum == 1 then
                    -- Exit Drum Mode.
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
                    drum = 0
                else
                    if note == 1 then
                        -- Exit Note Mode.
                        drawing = 0
                        cc(1, 123, 0)
                        for i = 48, 96 do
                            mem[128 + i] = 0
                        end
                        led_all(0)
                        led(8, 6, 0)
                        note = 0
                    end
                    -- Enter Drum Mode.
                    led_all(0)
                    for x = 0, 7 do
                        led(x, 8, 0)
                    end
                    for y = 0, 7 do
                        led(8, y, 0)
                    end
                    led(8, 5, 1)
                    cc(15, 120, 127)
                    drum = 1
                end
            else
                if note == 1 then
                    -- Exit Note Mode.
                    drawing = 0
                    cc(1, 123, 0)
                    for i = 48, 96 do
                        mem[128 + i] = 0
                    end
                    led_all(0)
                    led(8, 6, 0)
                    note = 0
                else
                    if drum == 1 then
                        -- Exit Drum Mode.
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
                        drum = 0
                    end
                    -- Enter Note Mode.
                    led_all(0)
                    draw_y = 0
                    draw_x = 0
                    drawing = 1
                    led(8, 5, 0)
                    led(8, 6, 1)
                    note = 1
                end
            end
        end
        if shift() == 1 or drum == 1 or note == 1 then
            return 1
        end
        return 0
    end

    return 0
end

function on_grid(x, y, z)
    if drum == 1 then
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

    if note == 1 then
        if map_ready == 0 then
            return 1
        end
        noteval = mem[64 + y * 8 + x]
        if z == 1 then
            count = mem[128 + noteval]
            if count == 0 then
                note_on(1, noteval, 100)
            end
            mem[128 + noteval] = count + 1
            for yy = 0, 7 do
                for xx = 0, 7 do
                    if mem[64 + yy * 8 + xx] == noteval then
                        led(xx, yy, 1)
                    end
                end
            end
        else
            count = mem[128 + noteval]
            if count > 0 then
                count = count - 1
                mem[128 + noteval] = count
                if count == 0 then
                    note_off(1, noteval)
                end
            end
            if count == 0 then
                for yy = 0, 7 do
                    for xx = 0, 7 do
                        if mem[64 + yy * 8 + xx] == noteval then
                            if (noteval % 12) == 0 then
                                led(xx, yy, 11)
                            else
                                led(xx, yy, 6)
                            end
                        end
                    end
                end
            end
        end
        return 1
    end

    return 0
end
