-- Simulate the separate LED diagnostic entry point, with no physical I/O.
local root = arg[1] or "."
local output = print
local gpio = {0, 1, 2, 3, 4, 24, 25, 26, 27, 28}
local physical = {41, 58, 40, 39, 57, 27, 29, 30, 25, 26}
local find = {20, 21, 14, 15, 26, 25}
local fixed = "V_GLOBAL_1V8"
local steps = {VLCD = 2, VMMC = 13, IB0 = 1}
local rail = {}
for _, pin in ipairs(gpio) do rail[pin] = pin <= 4 and "VLCD" or "VMMC" end

for i = 1, 4 do rail[find[i]] = fixed end

local function base_up(fault, at)
    local f = {now = 0, setups = 0, writes = 0, timers = 0, switches = 0, uart_closes = 0,
               vbat = 3895, reads = 0, inits = 0}
    function f.inject(kind, point) fault, at = kind, point end
    -- Keep failures observable even if the firmware catches an exception.
    local function check(ok)
        if not ok then f.invalid = true; error("unexpected hardware access") end
    end
    pmd = {LDO_VLCD = "VLCD", LDO_VMMC = "VMMC", ldoset = function(value, domain)
        check(steps[domain])
        f[domain] = true
        f.switches = f.switches + 1
        if value == 0 then
            check(not f.pin or f.close_failed)
            if domain == "IB0" then f.ib_off = true end
            if domain == "VLCD" and f.power == "LCD" then check(f.ib_off) end
            if fault == "off" and domain == at then return false end
            if f.power == "LCD" then
                check(domain == "IB0" or domain == "VLCD")
                f.power = domain == "IB0" and "VLCD" or "IB0"
            elseif f.power == domain then f.power = nil end
        else
            local pair = f.lcd and domain == "IB0" and f.power == "VLCD"
            check((pair or not f.power or f.power == domain) and not f.pin)
            check(value == steps[domain])
            if domain == "IB0" then f.ib_off = false end
            f.power = pair and "LCD" or domain -- allow partial power-up on failure
            if fault == "on" and domain == at then return false end
        end
    end}
    if fault ~= "no_init" then
        function pmd.libScriptInit() f.inits = f.inits + 1 end
    end
    if fault ~= "no_read" then
        function pmd.param_get()
            f.reads = f.reads + 1
            if fault == "read" then error("VBAT unavailable") end
            return 74, f.vbat, 4050
        end
    end
    if fault ~= "missing" then pmd.LDO_VBACKLIGHT_R = "IB0" end
    pmd.LDO_VBACKLIGHT_G, pmd.LDO_VBACKLIGHT_B, pmd.LDO_VBACKLIGHT_W = "IB1", "IB2", "IB3"
    function f.powered(pin)
        return rail[pin] == (f.power or fixed)
    end
    pio = {pin = {
        setval = function(value, pin)
            check(f.powered(pin) and pin == f.pin and (value == 0 or value == 1))
            f.writes, f.level = f.writes + 1, value
        end,
        close = function(pin)
            check(f.powered(pin) and pin == f.pin and f.level == 0)
            if fault == "close" and f.setups == at then f.close_failed = true; return false end
            f.pin = nil
        end
    }}
    for i = 0, 31 do pio["P0_" .. i] = i end
    package.loaded.pins = {setup = function(pin, initial)
        check(not f.pin and initial == 0 and f.powered(pin))
        if pin == 20 or pin == 21 then check(f.uart_ready) end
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
    uart = {USB = 0x81, setup = function(port) check(port == uart.USB) end,
        close = function(port)
            check(port == 2)
            f.uart_closes = f.uart_closes + 1
            if fault == "uart" then return false end
            f.uart_ready = true
        end,
        on = function(port, event, fn)
            assert(port == uart.USB and event == "receive")
            f.send = function(s) f.input = s; fn(); return f.line end
        end,
        read = function() local s = f.input; f.input = nil; return s end,
        write = function(port, line)
            assert(port == uart.USB)
            f.line = line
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
        f.send("BASE\nPIN 0\r\nSCAN\nFIND\nVMMC ON\nVMMC OFF\nVMMC AUTO\nIB0 ON\nVLCD ON\nLCD AUTO\n")
        local line = f.send("STATUS\n")
        assert(line:find("state=" .. state) and not f.invalid)
        assert(f.writes == writes and f.timers == timers and f.setups == setups)
        assert(not f.active and f.switches == switches and f.power == (fault == "off" and at or nil))
        if setups > 0 then assert(f.level == 0) end
        if fault ~= "close" then assert(not f.pin) end
        if state == "STOPPED" then
            assert(not line:match("gpio=%d"))
            local mode = line:match("mode=(%S+)")
            if mode == "BASE" then
                assert(line:find("phase=IDLE hold_ms=0 gpio=none domain=none"))
            elseif steps[mode] or mode == "LCD" then
                assert(line:find("phase=OFF") and line:find("domain=" .. mode) and line:find("hold_ms=0"))
            else
                assert(line:find("phase=UNKNOWN") and line:find("domain=none"))
            end
        end
    end
    return f
end

local f
local function switch(cmd)
    local stale = f.callback
    f.lcd = cmd:match("^LCD ") ~= nil
    assert(f.send(cmd .. "\r\n") == "OK " .. cmd .. "\r\n")
    local n, t, s, r = f.writes, f.timers, f.switches, f.reads
    stale()
    assert(f.writes == n and f.timers == t and f.switches == s and f.reads == r and not f.invalid)
end

local function sample(cycle, mv)
    return "project=gk21_led_test version=1.6.0 state=RUNNING mode=BASE phase=SAMPLE"
        .. " hold_ms=3000 gpio=none domain=none cycle=" .. cycle .. " vbat_mv=" .. mv
end

local function untouched()
    assert(not f.invalid and f.uart_closes == 0 and f.writes == 0 and f.switches == 0 and f.setups == 0)
end

f = base_up()
assert(f.inits > 0 and f.reads == 1 and f.report == sample(1, 3895))
local pending = f.callback
for _, mv in ipairs({3901, 0, -1, "bad", 3840}) do
    f.vbat = mv
    local expected = type(mv) == "number" and mv > 0 and mv or "unknown"
    assert(f.send("STATUS\n") == "OK STATUS " .. sample(1, expected) .. "\r\n")
    assert(f.active and f.callback == pending and f.timers == 1)
end
assert(f.reads == 6)
for i = 2, 5 do
    f.vbat = 3900 + i
    f.tick()
    assert(f.now == 3000 * (i - 1) and f.report == sample(i, f.vbat))
end
assert(f.send("STOP\n"):match("^OK STOP"))
f.check_stopped("STOPPED")
untouched()
for _, fault in ipairs({"no_init", "no_read", "read"}) do
    f = base_up(fault)
    local expected = fault == "no_init" and 3895 or "unknown"
    assert(f.report == sample(1, expected))
    f.tick()
    assert(f.report == sample(2, expected) and f.active)
    untouched()
end
f = base_up("timer", 1)
f.check_stopped("ERROR")
untouched()

f = base_up()
switch("PIN 25")
assert(f.pin == 25 and f.level == 1 and f.power == "VMMC")
switch("BASE")
assert(not f.pin and f.level == 0 and not f.power and f.report == sample(1, 3895))
f.tick()
assert(f.report == sample(2, 3895) and not f.invalid and f.uart_closes == 0)

-- The FIND regression tests count timer IDs from entry into that mode.
local function power_up(fault, at)
    local board = base_up(fault, fault == "timer" and at + 1 or at)
    board.send("FIND\n")
    return board
end

local function check_supply(domain, on, auto)
    local line = f.send("STATUS\n")
    assert(line == "OK STATUS " .. f.report .. "\r\n")
    assert(line:find("version=1.6.0 state=RUNNING", 1, true) and line:find("mode=" .. domain) and line:find("domain=" .. domain))
    assert(line:find("gpio=none") and line:find(on and "phase=ON" or "phase=OFF"))
    assert(f.power == (on and domain or nil) and not f.invalid and f.active == auto)
    assert(line:find(auto and "hold_ms=3000" or "hold_ms=0"))
    return line
end

f = power_up("missing")
assert(f.pin == 20 and f.level == 1 and f.report:find("mode=FIND"))
for _, cmd in ipairs({"IB0 ON", "IB0 OFF", "IB0 AUTO", "LCD ON", "LCD OFF", "LCD AUTO"}) do
    assert(f.send(cmd .. "\n"):match("^ERROR") and f.pin == 20 and f.switches == 0)
end
switch("VLCD AUTO")
check_supply("VLCD", true, true)
f.tick()
check_supply("VLCD", false, true)
assert(not f.IB0 and not f.VMMC and f.setups == 1)

for _, domain in ipairs({"LCD", "VLCD", "IB0", "VMMC"}) do
    f = power_up()
    switch(domain .. " AUTO")
    for i = 0, 6 do
        if i > 0 then f.tick() end
        local line = check_supply(domain, i % 2 == 0, true)
        assert(tonumber(line:match("cycle=(%d+)")) == math.floor(i / 2) + 1)
        assert(f.now == i * 3000)
        if domain == "LCD" then assert(f.switches == 2 * (i + 1)) end
    end
    for _, cmd in ipairs({"ON", "AUTO", "AUTO", "OFF", "OFF", "ON", "OFF", "AUTO"}) do
        switch(domain .. " " .. cmd)
        check_supply(domain, cmd ~= "OFF", cmd == "AUTO")
    end
    f.tick()
    check_supply(domain, false, true)
    assert(f.send("STOP\n"):match("^OK STOP"))
    f.check_stopped("STOPPED")
    assert(f.setups == 1 and not f.pin and (domain == "VMMC" or not f.VMMC))
end

for _, domain in ipairs({"VLCD", "IB0", "VMMC"}) do
    for _, fault in ipairs({"timer", "on", "off"}) do
        f = power_up(fault, fault == "timer" and 2 or domain)
        f.lcd = domain ~= "VMMC"
        f.send(domain == "VMMC" and "VMMC AUTO\n" or "LCD AUTO\n")
        if fault == "off" then f.tick() end
        f.check_stopped("ERROR")
        assert(f.setups == 1)
        if fault == "off" then
            f.inject(nil)
            local count = f.switches
            assert(f.send("STOP\n"):match("^OK STOP") and f.switches == count + 1 and not f.power)
        end
    end
end

f = power_up()
for _, cmd in ipairs({"VMMC ON", "IB0 ON", "VMMC AUTO", "VLCD AUTO", "LCD ON", "IB0 AUTO"}) do
    switch(cmd)
    check_supply(cmd:match("^%S+"), true, cmd:find("AUTO") ~= nil)
end
f.inject("off", "IB0")
f.send("VMMC ON\n")
f.check_stopped("ERROR")
assert(f.power == "IB0")

-- Count GPIO setup failures relative to SCAN. Keep timer IDs unique.
local function boot(fault, at)
    local scan = power_up()
    scan.setups = 0
    if fault == "timer" then at = at + scan.timers end
    scan.inject(fault, at)
    scan.send("SCAN\n")
    return scan
end
local function check_scan(mode, pins, pads)
    local initial_switches, start = f.switches, f.now
    local phases = 2 * #pins
    for i = 0, 2 * phases do
        if i > 0 then f.tick() end
        local index, level = math.floor(i / 2) % #pins + 1, 1 - i % 2
        local pin = pins[index]
        local released = mode == "FIND" and index > 2 and level == 0
        local values = {}
        for k, v in f.report:gmatch("([%w_]+)=(%S+)") do values[k] = v end
        assert(f.now == start + i * 3000 and f.level == level and not f.invalid)
        assert((released and not f.pin) or (not released and f.pin == pin))
        if mode == "FIND" then
            local expected = 2 * math.floor(i / phases) + (index > 4 and 1 or 0)
            assert(f.switches == initial_switches + expected and f.uart_closes == 1)
        else
            assert(f.switches == initial_switches + 2 * math.floor(i / 10))
        end
        assert(f.powered(pin) and values.domain == rail[pin])
        assert(values.project == "gk21_led_test" and values.version == "1.6.0" and values.state == "RUNNING")
        assert(tonumber(values.gpio) == pin and tonumber(values.physical) == pads[index])
        assert(values.phase == (released and "RELEASED" or level == 1 and "HIGH" or "LOW") and values.hold_ms == "3000")
        assert(values.index == index .. "/" .. #pins and tonumber(values.cycle) == math.floor(i / phases) + 1)
        assert(values.mode == mode and values.group == math.ceil(index / 2) .. "/" .. (#pins / 2))
        f.send("STA")
        assert(f.send("TUS\r\n") == "OK STATUS " .. f.report .. "\r\n")
    end
end

f = power_up("uart")
assert(f.uart_closes == 1 and f.setups == 0 and f.switches == 0)
f.check_stopped("ERROR")
f = power_up()
assert(f.switches == 0)
check_scan("FIND", find, {3, 4, 32, 31, 30, 29})
switch("SCAN")
check_scan("SCAN", gpio, physical)
local phases = 2 * #gpio
local writes, switches = f.writes, f.switches
local rejected = {"START", "FILL", "DRAIN", "PROBE", "RESET", "PIN 00", "PIN 0x", "PIN 000000000000x",
    "IB1 ON", "IB2 AUTO", "IB3 OFF", "IB0 15", "FLASHIB ON"}
for pin = 0, 31 do
    if not rail[pin] then rejected[#rejected + 1] = "PIN " .. pin end
end
for _, cmd in ipairs(rejected) do
    assert(f.send(cmd .. "\n"):match("^ERROR") and f.writes == writes and f.switches == switches and not f.invalid)
end

for pin in pairs(rail) do
    switch("PIN " .. pin)
    local start, switches = f.now, f.switches
    for i = 0, 4 do
        if i > 0 then f.tick() end
        assert(f.switches == switches and f.powered(pin))
        assert(f.pin == pin and f.level == 1 - i % 2 and f.now == start + 3000 * i)
        assert(f.send("STATUS\n"):find("gpio=" .. pin .. " .*hold_ms=3000 .*mode=PIN"))
    end
end
switch("FIND")
assert(f.pin == 20 and f.level == 1 and not f.power and f.uart_closes == 1)
switch("SCAN")
local start = f.now
f.advance(phases)
assert(f.now == start + 60000 and f.pin == gpio[1] and f.level == 1 and not f.invalid)
switch("IB0 ON")
check_supply("IB0", true, false)
switch("PIN 24")
assert(f.pin == 24 and f.level == 1 and f.active)
switch("VMMC AUTO")
check_supply("VMMC", true, true)
assert(f.send("STOP\n"):match("^OK STOP"))
f.check_stopped("STOPPED")

f = boot("close", 1)
assert(f.send("VMMC ON\n"):match("^ERROR"))
f.check_stopped("ERROR")
f.send("STOP\n")
assert(not f.invalid) -- never touch a released rail after a failed GPIO close

local function check_failures(start_scan, pins)
    for i = 1, 2 * #pins do
        f = start_scan()
        f.advance(i - 1)
        f.send("ST")
        assert(f.send("OP\r\n"):match("^OK STOP"))
        f.check_stopped("STOPPED")
        f = start_scan("timer", i)
        f.advance(i - 1)
        f.check_stopped("ERROR")
    end
    for i = 1, #pins do
        local close_tick = 2 * i - (pins == find and i > 2 and 1 or 0)
        for _, fault in ipairs({"close", "setup"}) do
            f = start_scan(fault, i)
            f.advance(fault == "close" and close_tick or 2 * (i - 1))
            assert(f.setups == i)
            f.check_stopped("ERROR")
        end
    end
end
check_failures(power_up, find)
check_failures(boot, gpio)
local function check_rail(start_scan, domain, first, last)
    for _, fault in ipairs({"on", "off"}) do
        local count = fault == "on" and first - 1 or last
        f = start_scan(fault, domain)
        f.advance(count * 2)
        assert(f.setups == count)
        f.check_stopped("ERROR")
    end
end
check_rail(power_up, "VMMC", 5, 6)
check_rail(boot, "VLCD", 1, 5)
check_rail(boot, "VMMC", 6, 10)
output("LED test passed: BASE/VBAT, FIND, UART2, LOW/release, SCAN, PIN, LCD/IB0/VMMC, STOP and failures")
