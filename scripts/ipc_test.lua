-- Spike-only IPC test: send Drum Mode CC 120/121 on channel 16.
-- Upload RAM-only; power cycle restores the saved script.

function init()
    set_tempo(500)
    n = 0
end

function on_tick(step)
    n = n + 1
    if n % 2 == 1 then
        cc(15, 120, 127)
        cc(15, 121, 5)
    else
        cc(15, 120, 0)
    end
end
