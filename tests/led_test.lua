-- Simulate the separate LED diagnostic entry point, with no physical I/O.
local root = arg[1] or "."
local output = print
local gpio = {0, 1, 2, 3, 4, 24, 25, 26, 27, 28}
local physical = {41, 58, 40, 39, 57, 27, 29, 30, 25, 26}
local rail = {}
for _, pin in ipairs(gpio) do rail[pin] = pin <= 4 and "VLCD" or "VMMC" end

local function boot(fault, at)
    local f = {now = 0, setups = 0, writes = 0, timers = 0, lines = {}, switches = 0}
    -- Keep failures observable even if the firmware catches an exception.
    local function check(ok)
        if not ok then f.invalid = true; error("unexpected hardware access") end
    end
    pmd = {LDO_VLCD = "VLCD", LDO_VMMC = "VMMC", ldoset = function(value, domain)
        f.switches = f.switches + 1
        if value == 0 then
            check(f.power == domain and (not f.pin or f.close_failed))
            if fault == "off" and domain == at then return false end
            f.power = nil
        else
            check(not f.power and not f.pin)
            check((domain == "VLCD" and value == 2) or (domain == "VMMC" and value == 13))
            f.power = domain -- allow partial power-up on failure
            if fault == "on" and domain == at then return false end
        end
        return true
    end}
    pio = {pin = {
        setval = function(value, pin)
            check(f.power and rail[pin] == f.power and pin == f.pin and (value == 0 or value == 1))
            f.writes, f.level = f.writes + 1, value
        end,
        close = function(pin)
            check(f.power and rail[pin] == f.power and pin == f.pin and f.level == 0)
            if fault == "close" and f.setups == at then f.close_failed = true; return false end
            f.pin = nil
        end
    }}
    for i = 0, 31 do pio["P0_" .. i] = i end
    package.loaded.pins = {setup = function(pin, initial)
        check(not f.pin and initial == 0 and f.power and rail[pin] == f.power)
        f.setups, f.pin, f.level = f.setups + 1, pin, nil
        if fault == "setup" and f.setups == at then return nil end
        return function() end
    end}
    package.loaded.sys = {
        init = function() end, run = function() end,
        timerStart = function(fn, ms)
            f.timers = f.timers + 1
            f.callback = fn
            f.tick = function() f.now = f.now + ms; fn() end
            if fault ~= "timer" or f.timers ~= at then return f.timers end
        end,
        timerStop = function(id) check(id == f.timers); f.cancelled = true end
    }
    package.loaded.log = {openTrace = function() end}
    print = function() end
    uart = {USB = 0x81, setup = function(port) assert(port == uart.USB) end,
        on = function(port, event, fn)
            assert(port == uart.USB and event == "receive")
            f.send = function(s) f.input = s; fn(); return f.lines[#f.lines] end
        end,
        read = function() local s = f.input; f.input = nil; return s end,
        write = function(port, line)
            assert(port == uart.USB)
            f.lines[#f.lines+1] = line
        end
    }
    dofile(root .. "/diagnostics/led/main.lua")
    function f.advance(n)
        for i = 1, n do f.tick() end
    end
    function f.check_stopped(state)
        local writes, timers, setups, switches = f.writes, f.timers, f.setups, f.switches
        if f.tick then f.tick() end -- deliberately deliver a cancelled callback
        f.send("PIN 0\r\nSCAN\n")
        local line = f.send("STATUS\n")
        assert(line:find("state=" .. state) and not f.invalid)
        assert(f.writes == writes and f.timers == timers and f.setups == setups)
        assert(f.switches == switches and (fault == "off" or not f.power))
        if setups > 0 then assert(f.level == 0) end
        if fault ~= "close" then assert(not f.pin) end
        if state == "STOPPED" then
            assert(f.cancelled and not line:match("gpio=%d") and line:find("phase=UNKNOWN") and line:find("domain=none"))
        end
    end
    return f
end

local f = boot()
local phases = 2 * #gpio
for i = 0, 2 * phases do
    if i > 0 then f.tick() end
    local index, level = math.floor(i / 2) % #gpio + 1, 1 - i % 2
    assert(f.now == i * 3000 and f.pin == gpio[index] and f.level == level and not f.invalid)
    local report = assert(f.lines[#f.lines]:match("^LED (.*)\r\n$"))
    local values = {}
    for k, v in report:gmatch("([%w_]+)=(%S+)") do values[k] = v end
    assert(f.switches == 1 + 2 * math.floor(i / 10) and f.power == rail[gpio[index]] and values.domain == f.power)
    assert(values.project == "gk21_led_test" and values.version == "1.2.0" and values.state == "RUNNING")
    assert(tonumber(values.gpio) == gpio[index] and tonumber(values.physical) == physical[index])
    assert(values.phase == (level == 1 and "HIGH" or "LOW") and values.hold_ms == "3000")
    assert(values.index == index .. "/10" and tonumber(values.cycle) == math.floor(i / phases) + 1)
    assert(values.mode == "SCAN" and values.group == math.ceil(index / 2) .. "/5")
    f.send("STA")
    assert(f.send("TUS\r\n") == "OK STATUS " .. report .. "\r\n")
end
local writes, switches = f.writes, f.switches
local rejected = {"START", "FILL", "DRAIN", "PROBE", "RESET", "PIN 00", "PIN 0x", "PIN 000000000000x"}
for pin = 0, 31 do
    if not rail[pin] then rejected[#rejected + 1] = "PIN " .. pin end
end
for _, cmd in ipairs(rejected) do
    assert(f.send(cmd .. "\n"):match("^ERROR") and f.writes == writes and f.switches == switches and not f.invalid)
end

local function switch(cmd)
    local stale = f.callback
    assert(f.send(cmd .. "\r\n") == "OK " .. cmd .. "\r\n")
    local n, t = f.writes, f.timers
    stale()
    assert(f.writes == n and f.timers == t and not f.invalid)
end
for _, pin in ipairs(gpio) do
    switch("PIN " .. pin)
    local start, switches = f.now, f.switches
    for i = 0, 4 do
        if i > 0 then f.tick() end
        assert(f.switches == switches and f.power == rail[pin])
        assert(f.pin == pin and f.level == 1 - i % 2 and f.now == start + 3000 * i)
        assert(f.send("STATUS\n"):find("gpio=" .. pin .. " .*hold_ms=3000 .*mode=PIN"))
    end
end
switch("SCAN")
local start = f.now
f.advance(phases)
assert(f.now == start + 60000 and f.pin == gpio[1] and f.level == 1 and not f.invalid)

for i = 1, phases do
    f = boot()
    f.advance(i - 1)
    f.send("ST")
    assert(f.send("OP\r\n"):match("^OK STOP"))
    f.check_stopped("STOPPED")
    f = boot("timer", i)
    f.advance(i - 1)
    f.check_stopped("ERROR")
end
for i = 1, #gpio do
    for _, fault in ipairs({"close", "setup"}) do
        f = boot(fault, i)
        f.advance(fault == "close" and 2 * i or 2 * (i - 1))
        assert(f.setups == i)
        f.check_stopped("ERROR")
    end
end
for _, domain in ipairs({"VLCD", "VMMC"}) do
    local prior = domain == "VLCD" and 0 or 5
    f = boot("on", domain)
    f.advance(prior * 2)
    assert(f.setups == prior)
    f.check_stopped("ERROR")
    f = boot("off", domain)
    f.advance((prior + 5) * 2)
    assert(f.setups == prior + 5)
    f.check_stopped("ERROR")
end
output("LED scan passed: VLCD/VMMC sequencing, 60s loop, 3s phases, PIN, STOP, stale callbacks and failures")
