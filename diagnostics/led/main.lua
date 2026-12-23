-- Standalone Air724UG test. Do not load the water controller or netLed here.
PROJECT = "gk21_led_test"
VERSION = "1.0.0"

local sys = require "sys"
local log = require "log"
local pins = require "pins"
log.openTrace(true)
sys.init(0, 0)

-- GPIO12 drives the board indicator. Check the external connector with a meter.
local pin = assert(pio.P0_12, "GPIO12 unavailable")
local hold_ms = 3000
local state, level, timer = "STOPPED", nil, nil

local function report(line)
    print(line)
    uart.write(uart.USB, line .. "\r\n")
end

local function status()
    local phase = level == 1 and "HIGH" or level == 0 and "LOW" or "UNKNOWN"
    return string.format("project=%s version=%s state=%s gpio=12 physical=53 phase=%s hold_ms=%d",
        PROJECT, VERSION, state, phase, hold_ms)
end

local function attempt(fn, ...)
    local ok, result = pcall(fn, ...)
    return ok and result ~= false
end

local function stop()
    if state == "STOPPED" then return true end
    state = "STOPPED"
    local pending = timer
    timer, level = nil, nil
    local cancelled = not pending or attempt(sys.timerStop, pending)
    local low = attempt(pio.pin.setval, 0, pin)
    local closed = attempt(pio.pin.close, pin)
    if not (cancelled and low and closed) then state = "ERROR" end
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

local function toggle()
    if state ~= "RUNNING" then return end
    local next_level = level == 1 and 0 or 1
    assert(pio.pin.setval(next_level, pin) ~= false, "GPIO12 write failed")
    level = next_level
    -- Check each rearm so a timer failure cannot silently leave the pin HIGH.
    timer = sys.timerStart(function()
        timer = nil
        guarded(toggle)
    end, hold_ms)
    assert(type(timer) == "number" and timer > 0, "LED timer failed")
    report("LED " .. status())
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
                if cmd == "STATUS" then
                    report("OK STATUS " .. status())
                elseif cmd == "STOP" then
                    report(stop() and "OK STOP stopped" or "ERROR STOP cleanup_failed")
                elseif cmd ~= "" then
                    report("ERROR use STATUS or STOP")
                end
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
    assert(type(pins.setup(pin, 0)) == "function", "GPIO12 setup failed")
    toggle()
end)
sys.run()
