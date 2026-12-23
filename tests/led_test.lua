-- Simulate the separate LED diagnostic entry point, with no physical I/O.
local root = arg[1] or "."
local output = print
local function boot(fail_timer)
    local f = {now = 0, writes = {}, lines = {}, wrong_pin = false, timers = 0}
    local function check(pin)
        if pin ~= 12 then f.wrong_pin = true; error("unexpected GPIO") end
    end
    pio = {P0_12 = 12, pin = {
        setval = function(value, pin)
            check(pin)
            f.writes[#f.writes+1] = {value, f.now}
        end,
        close = function(pin) check(pin); f.closed = true end
    }}
    package.loaded.pins = {setup = function(pin, initial)
        check(pin)
        assert(initial == 0)
        return function() end
    end}
    package.loaded.sys = {
        init = function() end, run = function() end,
        timerStart = function(fn, ms)
            f.timers = f.timers + 1
            f.tick = function() f.now = f.now + ms; fn() end
            if f.timers ~= fail_timer then return f.timers end
        end,
        timerStop = function(id) assert(id == f.timers); f.cancelled = true end
    }
    package.loaded.log = {openTrace = function() end}
    print = function() end
    uart = {USB = 0x81, setup = function(port) assert(port == uart.USB) end,
        on = function(port, event, fn)
            assert(port == uart.USB and event == "receive")
            f.send = function(s) f.input = s; fn() end
        end,
        read = function() local s = f.input; f.input = nil; return s end,
        write = function(port, line)
            assert(port == uart.USB)
            f.lines[#f.lines+1] = line
        end
    }
    dofile(root .. "/diagnostics/led/main.lua")
    return f
end

local f = boot()
for i = 1, 7 do
    local expected = i % 2
    assert(#f.writes == i and f.writes[i][1] == expected)
    assert(f.writes[i][2] == (i-1)*3000)
    assert(f.lines[i]:find("phase=" .. (expected == 1 and "HIGH" or "LOW") .. " hold_ms=3000"))
    if i < 7 then f.tick() end
end
f.send("FILL\r\nDRAIN\nSTA")
f.send("TUS\r\n")
assert(f.lines[#f.lines]:match("^OK STATUS project=gk21_led_test .*state=RUNNING gpio=12 physical=53 phase=HIGH"))
assert(#f.writes == 7 and not f.wrong_pin)
f.send("ST")
f.send("OP\r\n")
assert(f.lines[#f.lines]:match("^OK STOP") and f.cancelled and f.closed)
f.tick()
assert(#f.writes == 8 and f.writes[8][1] == 0 and not f.wrong_pin)
for _, failure in ipairs({1, 3}) do
    f = boot(failure)
    for i = 2, failure do f.tick() end
    assert(f.closed and f.writes[#f.writes][1] == 0 and not f.wrong_pin)
    f.tick()
    f.send("STATUS\n")
    assert(f.lines[#f.lines]:find("state=ERROR") and #f.writes == failure+1)
end
output("LED test passed: 3s HIGH/LOW, USB status/stop, pin isolation, timer failure and late callbacks")
