-- Simulate the separate LED diagnostic entry point, with no physical I/O.
local root = arg[1] or "."
local output = print
local gpio = {0, 1, 2, 3, 4, 24, 25, 26, 27, 28}
local physical = {41, 58, 40, 39, 57, 27, 29, 30, 25, 26}
local rail = {}
for _, pin in ipairs(gpio) do rail[pin] = pin <= 4 and "VLCD" or "VMMC" end

local function power_up(fault, at)
    local f = {now = 0, setups = 0, writes = 0, timers = 0, lines = {}, switches = 0}
    function f.inject(kind, point) fault, at = kind, point end
    -- Keep failures observable even if the firmware catches an exception.
    local function check(ok)
        if not ok then f.invalid = true; error("unexpected hardware access") end
    end
    pmd = {LDO_VLCD = "VLCD", LDO_VMMC = "VMMC", ldoset = function(value, domain)
        check(domain == "VMMC" or domain == "VLCD")
        if domain == "VLCD" then f.lcd = true end
        f.switches = f.switches + 1
        if value == 0 then
            check(not f.pin or f.close_failed)
            if fault == "off" and domain == at then return false end
            if f.power == domain then f.power = nil end
        else
            check((not f.power or f.power == domain) and not f.pin)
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
            check(not f.active and ms == 3000)
            f.timers = f.timers + 1
            f.callback = fn
            f.tick = function() assert(f.active); f.active = false; f.now = f.now + ms; fn() end
            if fault ~= "timer" or f.timers ~= at then f.active = true; return f.timers end
        end,
        timerStop = function(id) check(id == f.timers); f.active = false end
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
            if line:match("^LED ") then f.report = line:match("^LED (.*)\r\n$") end
        end
    }
    dofile(root .. "/diagnostics/led/main.lua")
    function f.advance(n)
        for i = 1, n do f.tick() end
    end
    function f.check_stopped(state)
        local writes, timers, setups, switches = f.writes, f.timers, f.setups, f.switches
        if f.callback then f.callback() end -- deliberately deliver a cancelled callback
        f.send("PIN 0\r\nSCAN\nVMMC ON\nVMMC OFF\nVMMC AUTO\n")
        local line = f.send("STATUS\n")
        assert(line:find("state=" .. state) and not f.invalid)
        assert(f.writes == writes and f.timers == timers and f.setups == setups)
        assert(not f.active and f.switches == switches and (fault == "off" or not f.power))
        if setups > 0 then assert(f.level == 0) end
        if fault ~= "close" then assert(not f.pin) end
        if state == "STOPPED" then
            assert(not line:match("gpio=%d"))
            if line:find("mode=VMMC") then
                assert(line:find("phase=OFF") and line:find("domain=VMMC") and line:find("hold_ms=0"))
            else
                assert(line:find("phase=UNKNOWN") and line:find("domain=none"))
            end
        end
    end
    return f
end

local f = power_up()
local function switch(cmd)
    local stale = f.callback
    assert(f.send(cmd .. "\r\n") == "OK " .. cmd .. "\r\n")
    local n, t, s = f.writes, f.timers, f.switches
    stale()
    assert(f.writes == n and f.timers == t and f.switches == s and not f.invalid)
end

local function check_vmmc(on, auto)
    local line = f.send("STATUS\n")
    assert(line == "OK STATUS " .. f.report .. "\r\n")
    assert(line:find("version=1.3.0 state=RUNNING", 1, true) and line:find("mode=VMMC") and line:find("domain=VMMC"))
    assert(line:find("gpio=none") and line:find(on and "phase=ON" or "phase=OFF"))
    assert(f.power == (on and "VMMC" or nil) and not f.invalid and f.active == auto)
    assert(line:find(auto and "hold_ms=3000" or "hold_ms=0"))
    return line
end
for i = 0, 6 do
    if i > 0 then f.tick() end
    local line = check_vmmc(i % 2 == 0, true)
    assert(tonumber(line:match("cycle=(%d+)")) == math.floor(i / 2) + 1)
    assert(f.now == i * 3000)
end
for _, cmd in ipairs({"ON", "AUTO", "AUTO", "OFF", "OFF", "ON", "OFF", "AUTO"}) do
    switch("VMMC " .. cmd)
    check_vmmc(cmd ~= "OFF", cmd == "AUTO")
end
f.tick()
check_vmmc(false, true)
assert(f.setups == 0 and f.writes == 0 and not f.lcd)
assert(f.send("STOP\n"):match("^OK STOP"))
f.check_stopped("STOPPED")

for _, fault in ipairs({"timer", "on", "off"}) do
    f = power_up(fault, fault == "timer" and 1 or "VMMC")
    if fault == "off" then f.tick() end
    f.check_stopped("ERROR")
    assert(f.setups == 0 and not f.lcd)
end

-- Enter GPIO scan after a healthy first VMMC pulse. Keep timer IDs unique.
local function boot(fault, at)
    local scan = power_up()
    if fault == "timer" then at = at + scan.timers end
    scan.inject(fault, at)
    scan.send("SCAN\n")
    return scan
end
f = boot()
local initial_switches = f.switches
local phases = 2 * #gpio
for i = 0, 2 * phases do
    if i > 0 then f.tick() end
    local index, level = math.floor(i / 2) % #gpio + 1, 1 - i % 2
    assert(f.now == i * 3000 and f.pin == gpio[index] and f.level == level and not f.invalid)
    local report = assert(f.report)
    local values = {}
    for k, v in report:gmatch("([%w_]+)=(%S+)") do values[k] = v end
    assert(f.switches == initial_switches + 2 * math.floor(i / 10))
    assert(f.power == rail[gpio[index]] and values.domain == f.power)
    assert(values.project == "gk21_led_test" and values.version == "1.3.0" and values.state == "RUNNING")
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
switch("VMMC ON")
check_vmmc(true, false)
switch("PIN 24")
assert(f.pin == 24 and f.level == 1 and f.active)
switch("VMMC AUTO")
check_vmmc(true, true)
assert(f.send("STOP\n"):match("^OK STOP"))
f.check_stopped("STOPPED")

f = boot("close", 1)
assert(f.send("VMMC ON\n"):match("^ERROR"))
f.check_stopped("ERROR")
f.send("STOP\n")
assert(not f.invalid) -- never touch a released rail after a failed GPIO close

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
    f = boot()
    f.inject("off", domain)
    f.advance((prior + 5) * 2)
    assert(f.setups == prior + 5)
    f.check_stopped("ERROR")
end
output("LED test passed: VMMC-only pulses and holds, VLCD/VMMC scan, PIN, STOP, stale callbacks and failures")
