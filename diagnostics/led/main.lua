-- Standalone Air724UG test. Do not load the water controller or netLed here.
PROJECT = "gk21_led_test"
VERSION = "1.6.0"

local sys = require "sys"
local log = require "log"
local pins = require "pins"
log.openTrace(true)
sys.init(0, 0)

-- Unloaded bench test only. VLCD and VMMC are never enabled together.
-- LuaTask V2.4.4 pins.lua: VLCD step 2 (~1.83 V), VMMC step 13 (~3.05 V).
local lcd = {name="VLCD", step=2}
local mmc = {name="VMMC", step=13}
-- RGB_IB0 is a current sink. Use only the lowest nonzero backlight setting.
local ib0 = {name="IB0", step=1}
local display = {name="LCD", channels={lcd, ib0}}
local direct = {LCD=display, VLCD=lcd, IB0=ib0, VMMC=mmc}
local scan = {
    {gpio=0, physical=41, rail=lcd},  {gpio=1, physical=58, rail=lcd},
    {gpio=2, physical=40, rail=lcd},  {gpio=3, physical=39, rail=lcd},
    {gpio=4, physical=57, rail=lcd},  {gpio=24, physical=27, rail=mmc},
    {gpio=25, physical=29, rail=mmc}, {gpio=26, physical=30, rail=mmc},
    {gpio=27, physical=25, rail=mmc}, {gpio=28, physical=26, rail=mmc}
}
-- Fixed 1.8 V needs no LDO calls. On this bench UART2 is unused, USB stays open.
local v18 = {name="V_GLOBAL_1V8", channels={}}
local find = {
    {gpio=20, physical=3, rail=v18, uart2=true},
    {gpio=21, physical=4, rail=v18, uart2=true},
    -- Four possible traces near the bottom edge; mapping to the header is unknown.
    {gpio=14, physical=32, rail=v18, release_low=true},
    {gpio=15, physical=31, rail=v18, release_low=true},
    {gpio=26, physical=30, rail=mmc, release_low=true},
    {gpio=25, physical=29, rail=mmc, release_low=true}
}
local sequences = {SCAN=scan, FIND=find}
local hold_ms = 3000
local state, mode, candidates = "STOPPED", "BASE", find
local index, cycle = 1, 0
local pin, level, timer, rail, fixed
local uart2_closed, released_phase = false, false
local active = {}

local function report(line)
    print(line)
    uart.write(uart.USB, line .. "\r\n")
end

-- Same VBAT source as LuaTask V2.4.4 misc.getVbatt(). This is the module
-- supply monitor, not an ADC connected to the six-pin header.
local function read_vbat()
    if type(pmd.libScriptInit) == "function" then pmd.libScriptInit() end
    local _, mv = pmd.param_get()
    if type(mv) == "number" and mv > 0 and mv < 10000 then return math.floor(mv) end
end

local function status()
    if mode == "BASE" then
        local ok, mv = pcall(read_vbat)
        local running = state == "RUNNING"
        return string.format("project=%s version=%s state=%s mode=BASE phase=%s hold_ms=%d gpio=none domain=none cycle=%d vbat_mv=%s",
            PROJECT, VERSION, state, running and "SAMPLE" or "IDLE", running and hold_ms or 0,
            cycle, ok and mv or "unknown")
    end
    if direct[mode] then
        local phase = state == "ERROR" and "UNKNOWN" or (rail and "ON" or "OFF")
        local duration = state == "RUNNING" and not fixed and hold_ms or 0
        return string.format("project=%s version=%s state=%s mode=%s phase=%s hold_ms=%d gpio=none domain=%s cycle=%d",
            PROJECT, VERSION, state, mode, phase, duration, mode, cycle)
    end
    local phase = released_phase and "RELEASED" or level == 1 and "HIGH" or level == 0 and "LOW" or "UNKNOWN"
    local item = candidates[index]
    local selected = pin or released_phase
    return string.format("project=%s version=%s state=%s gpio=%s physical=%s phase=%s hold_ms=%d"
        .. " group=%d/%d index=%d/%d cycle=%d mode=%s domain=%s",
        PROJECT, VERSION, state, selected and item.gpio or "none", selected and item.physical or "none",
        phase, hold_ms, math.ceil(index/2), math.ceil(#candidates/2), index, #candidates, cycle, mode,
        rail and rail.name or "none")
end

local function attempt(fn, ...)
    local ok, result = pcall(fn, ...)
    return ok and result ~= false
end

local function release()
    if not pin then return true end
    if not rail then return false end
    local low = level == 0 or attempt(pio.pin.setval, 0, pin)
    local closed = attempt(pio.pin.close, pin)
    level = nil
    if closed then pin = nil end
    return low and closed
end

local function power_off()
    -- Turn off the sink before removing LCD power, even after partial startup.
    -- Attempt all outstanding channels and retain failures for a later STOP.
    for i = #active, 1, -1 do
        if attempt(pmd.ldoset, 0, active[i].id) then table.remove(active, i) end
    end
    if #active > 0 then return false end
    rail = nil
    return true
end

local function select_rail(next_rail)
    if rail == next_rail then return end
    assert(power_off(), "LDO off failed")
    rail = next_rail
    for _, channel in ipairs(rail.channels or {rail}) do
        -- A failed call may have already changed the hardware.
        active[#active + 1] = channel
        assert(pmd.ldoset(channel.step, channel.id) ~= false, channel.name .. " on failed")
    end
end

local function cancel_timer()
    local pending = timer
    timer = nil
    return not pending or attempt(sys.timerStop, pending)
end

local function stop()
    state = "STOPPED"
    released_phase = false
    local cancelled = cancel_timer()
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

local function advance_gpio()
    if released_phase or (level == 0 and mode ~= "PIN") then
        assert(release(), "GPIO release failed")
        released_phase = false
        index = index % #candidates + 1
        if index == 1 then cycle = cycle + 1 end
    elseif level == 0 then
        cycle = cycle + 1
    end
    local item = candidates[index]
    if not pin then
        if item.uart2 and not uart2_closed then
            assert(uart.close(2) ~= false, "UART2 close failed")
            uart2_closed = true
        end
        select_rail(item.rail)
        pin = item.gpio
        assert(type(pins.setup(pin, 0)) == "function", "GPIO setup failed")
    end
    if level == 1 and mode == "FIND" and item.release_low then
        -- Compare an actual release with the sustained LOW used in earlier scans.
        assert(release(), "GPIO release failed")
        released_phase = true
        return
    end
    local next_level = level == 1 and 0 or 1
    level = nil
    assert(pio.pin.setval(next_level, pin) ~= false, "GPIO write failed")
    level = next_level
end

local function advance()
    if state ~= "RUNNING" then return end
    if mode == "BASE" then
        cycle = cycle + 1
    elseif direct[mode] then
        -- A new AUTO run starts with a full ON interval, even if already on.
        if fixed == "ON" or (not fixed and (cycle == 0 or not rail)) then
            select_rail(direct[mode])
            cycle = cycle + 1
        else
            assert(power_off(), mode .. " off failed")
        end
    else
        advance_gpio()
    end
    if not fixed then
        -- Ignore callbacks queued before STOP or a change of test mode.
        local id
        id = sys.timerStart(function()
            if not id or timer ~= id then return end
            timer = nil
            guarded(advance)
        end, hold_ms)
        assert(type(id) == "number" and id > 0, "LED timer failed")
        timer = id
    end
    report("LED " .. status())
end

local function command(cmd)
    if cmd == "" then return end
    if cmd == "STATUS" then return report("OK STATUS " .. status()) end
    if cmd == "STOP" then return report(stop() and "OK STOP stopped" or "ERROR STOP cleanup_failed") end
    if state ~= "RUNNING" then return report("ERROR restart_required") end
    if cmd == "BASE" then
        if not stop() then return report("ERROR BASE cleanup_failed") end
        state, mode, fixed, cycle = "RUNNING", "BASE", nil, 0
        advance()
        return report("OK BASE")
    end
    local name, action = cmd:match("^(%w+) (%u+)$")
    if direct[name] and (action == "ON" or action == "OFF" or action == "AUTO") then
        -- Holding the current phase must not pulse the supply.
        if mode == name then
            assert(cancel_timer(), "timer stop failed")
        elseif not stop() then
            return report("ERROR " .. name .. " cleanup_failed")
        end
        state, mode, cycle = "RUNNING", name, 0
        fixed = action ~= "AUTO" and action or nil
        advance()
        return report("OK " .. cmd)
    end
    local list = sequences[cmd]
    if not list then
        for _, sequence in ipairs({scan, find}) do
            for _, item in ipairs(sequence) do
                if cmd == "PIN " .. item.gpio then list = {item} end
            end
        end
    end
    if not list then return report("ERROR invalid or unavailable command") end
    if not stop() then return report("ERROR mode_change cleanup_failed") end
    fixed = nil
    mode, candidates, index, cycle = sequences[cmd] and cmd or "PIN", list, 1, 1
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
    ib0.id = pmd.LDO_VBACKLIGHT_R
    if not ib0.id or ib0.id == lcd.id or ib0.id == mmc.id then
        direct.LCD, direct.IB0 = nil, nil
        print("LED IB0 unavailable; LCD and IB0 disabled")
    end
    assert(uart.USB == 0x81, "USB unavailable")
    assert(uart.setup(uart.USB, 0, 0, uart.PAR_NONE, uart.STOP_1) ~= false, "USB setup failed")
    assert(uart.on(uart.USB, "receive", function() guarded(receive) end) ~= false, "USB receive failed")
    state = "RUNNING"
    advance()
end)
sys.run()
