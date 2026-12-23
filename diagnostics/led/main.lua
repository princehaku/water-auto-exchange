-- Standalone Air724UG test. Do not load the water controller or netLed here.
PROJECT = "gk21_led_test"
VERSION = "1.2.0"

local sys = require "sys"
local log = require "log"
local pins = require "pins"
log.openTrace(true)
sys.init(0, 0)

-- Unloaded bench test only. Never enable both test supplies together.
-- LuaTask V2.4.4 pins.lua: VLCD step 2 (~1.83 V), VMMC step 13 (~3.05 V).
local lcd = {name="VLCD", step=2}
local mmc = {name="VMMC", step=13}
local candidates = {
    {gpio=0, physical=41, rail=lcd},  {gpio=1, physical=58, rail=lcd},
    {gpio=2, physical=40, rail=lcd},  {gpio=3, physical=39, rail=lcd},
    {gpio=4, physical=57, rail=lcd},  {gpio=24, physical=27, rail=mmc},
    {gpio=25, physical=29, rail=mmc}, {gpio=26, physical=30, rail=mmc},
    {gpio=27, physical=25, rail=mmc}, {gpio=28, physical=26, rail=mmc}
}
local hold_ms = 3000
local state, mode = "STOPPED", "SCAN"
local index, cycle = 1, 1
local pin, level, timer, rail

local function report(line)
    print(line)
    uart.write(uart.USB, line .. "\r\n")
end

local function status()
    local phase = level == 1 and "HIGH" or level == 0 and "LOW" or "UNKNOWN"
    local item = candidates[index]
    return string.format("project=%s version=%s state=%s gpio=%s physical=%s phase=%s hold_ms=%d"
        .. " group=%d/%d index=%d/%d cycle=%d mode=%s domain=%s",
        PROJECT, VERSION, state, pin and item.gpio or "none", pin and item.physical or "none",
        phase, hold_ms, math.ceil(index/2), #candidates/2, index, #candidates, cycle, mode,
        rail and rail.name or "none")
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

local function power_off()
    if not rail then return true end
    if not attempt(pmd.ldoset, 0, rail.id) then return false end
    rail = nil
    return true
end

local function select_rail(next_rail)
    if rail == next_rail then return end
    assert(power_off(), "LDO off failed")
    -- Record ownership before the call so cleanup covers partial failures.
    rail = next_rail
    assert(pmd.ldoset(rail.step, rail.id) ~= false, "LDO on failed")
end

local function stop()
    state = "STOPPED"
    local pending = timer
    timer = nil
    local cancelled = not pending or attempt(sys.timerStop, pending)
    local released = release()
    local off = power_off()
    if not (released and off and cancelled) then state = "ERROR" end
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
        select_rail(candidates[index].rail)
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
    local target
    for i, item in ipairs(candidates) do
        if cmd == "PIN " .. item.gpio then target = i end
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
    assert(pmd and type(pmd.ldoset) == "function", "LDO control unavailable")
    lcd.id = assert(pmd.LDO_VLCD, "VLCD unavailable")
    mmc.id = assert(pmd.LDO_VMMC, "VMMC unavailable")
    assert(lcd.id ~= mmc.id, "invalid LDO ids")
    assert(uart.USB == 0x81, "USB unavailable")
    assert(uart.setup(uart.USB, 0, 0, uart.PAR_NONE, uart.STOP_1) ~= false, "USB setup failed")
    assert(uart.on(uart.USB, "receive", function() guarded(receive) end) ~= false, "USB receive failed")
    state = "RUNNING"
    advance()
end)
sys.run()
