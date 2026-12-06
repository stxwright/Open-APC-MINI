-- Temporary probe for the bounded Lua parameter SysEx (mem[480..483]).
-- Emits the four values as CC 100..103 on channel 16 once a second.
-- Upload RAM-only for QA; re-flash the Drum+Note image afterwards.

function init()
    set_tempo(1000)
end

function on_tick(step)
    cc(15, 100, mem[480])
    cc(15, 101, mem[481])
    cc(15, 102, mem[482])
    cc(15, 103, mem[483])
end

function on_grid(x, y, z)
    return 0
end

function on_button(group, index, z)
    return 0
end
