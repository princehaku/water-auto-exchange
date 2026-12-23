-- Standalone Air724UG test. Do not load the water controller or netLed here.
PROJECT = "gk21_led_test"
VERSION = "1.1.0"

local sys = require "sys"
local log = require "log"
local pins = require "pins"
log.openTrace(true)
sys.init(0, 0)

-- Unloaded bench test only. Fixed 1.8 V domain, two candidates per group.
-- GPIO5/23 are water outputs. GPIO12 only toggled the board indicator.
local candidates = {
    {gpio=9, physical=52},  {gpio=10, physical=54},
    {gpio=11, physical=55}, {gpio=17, physical=50},
    {gpio=15, physical=31}, {gpio=14, physical=32},
    {gpio=19, physical=37}, {gpio=18, physical=38},
    {gpio=13, physical=43}, {gpio=22, physical=7}
}
local hold_ms = 3000
local state, mode = "STOPPED", "SCAN"
local index, cycle = 1, 1
local pin, level, timer

local function report(line)
    print(line)
    uart.write(uart.USB, line .. "\r\n")
end

local function status()
    local phase = level == 1 and "HIGH" or level == 0 and "LOW" or "UNKNOWN"
    local item = candidates[index]
    return string.format("project=%s version=%s state=%s gpio=%s physical=%s phase=%s hold_ms=%d"
        .. " index=%d/%d cycle=%d group=%d/%d mode=%s",
        PROJECT, VERSION, state, pin and item.gpio or "none", pin and item.physical or "none",
        phase, hold_ms, index, #candidates, cycle, math.ceil(index/2), #candidates/2, mode)
end

local function attempt(fn, ...)
    local ok, result = pcall(fn, ...)
    return ok and result ~= false
end

local function release()
    if not pin then return true end
    local low = level == 0 or attempt(pio.pin.setval, 0, pin)
    local closed = attempt(pio.pin.close, pin)
    level = nil
    if closed then pin = nil end
    return low and closed
end

local function stop()
    state = "STOPPED"
    local pending = timer
    timer = nil
    local cancelled = not pending or attempt(sys.timerStop, pending)
    if not release() or not cancelled then state = "ERROR" end
    return state == "STOPPED"
end

local function guarded(fn)
    local ok, err = pcall(fn)
    if not ok then
        local released = stop()
        state = "ERROR"
        print("LED ERROR", err, "released", released)
    end
end

local function advance()
    if state ~= "RUNNING" then return end
    if level == 0 and mode == "SCAN" then
        assert(release(), "GPIO release failed")
        index = index % #candidates + 1
        if index == 1 then cycle = cycle + 1 end
    elseif level == 0 then
        cycle = cycle + 1
    end
    if not pin then
        pin = candidates[index].gpio
        assert(type(pins.setup(pin, 0)) == "function", "GPIO setup failed")
    end
    local next_level = level == 1 and 0 or 1
    level = nil
    assert(pio.pin.setval(next_level, pin) ~= false, "GPIO write failed")
    level = next_level
    -- Ignore callbacks queued before STOP or a change of test mode.
    local id
    id = sys.timerStart(function()
        if not id or timer ~= id then return end
        timer = nil
        guarded(advance)
    end, hold_ms)
    assert(type(id) == "number" and id > 0, "LED timer failed")
    timer = id
    report("LED " .. status())
end

local function command(cmd)
    if cmd == "" then return end
    if cmd == "STATUS" then return report("OK STATUS " .. status()) end
    if cmd == "STOP" then return report(stop() and "OK STOP stopped" or "ERROR STOP cleanup_failed") end
    if state ~= "RUNNING" then return report("ERROR restart_required") end
    local selected = tonumber(cmd:match("^PIN ([1-9]%d?)$") or "")
    local target
    for i, item in ipairs(candidates) do
        if selected == item.gpio then target = i end
    end
    if not target and cmd ~= "SCAN" then return report("ERROR use STATUS, STOP, SCAN or PIN <candidate>") end
    assert(stop(), "mode change cleanup failed")
    mode, index, cycle = target and "PIN" or "SCAN", target or 1, 1
    state = "RUNNING"
    advance()
    report("OK " .. cmd)
end

local pending = ""
local function receive()
    while true do
        local chunk = uart.read(uart.USB, "*l", 0)
        if not chunk or chunk == "" then return end
        for char in chunk:gmatch(".") do
            if char == "\r" or char == "\n" then
                local cmd = pending:upper()
                pending = ""
                command(cmd)
            elseif #pending < 16 then
                pending = pending .. char
            end
        end
    end
end

guarded(function()
    assert(uart.USB == 0x81, "USB unavailable")
    assert(uart.setup(uart.USB, 0, 0, uart.PAR_NONE, uart.STOP_1) ~= false, "USB setup failed")
    assert(uart.on(uart.USB, "receive", function() guarded(receive) end) ~= false, "USB receive failed")
    state = "RUNNING"
    advance()
end)
sys.run()
