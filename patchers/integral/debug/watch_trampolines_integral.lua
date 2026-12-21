-- Trampoline watchdog for MGS1 Integral patched binary
-- Periodically checks that trampoline code at 0x800918B4-0x80091948
-- hasn't been overwritten. Prints an alert and pauses emulation if corruption
-- is detected.
--
-- Usage: Load in PCSX-Redux Lua console. Call watch_start() to begin monitoring.
--        Call watch_stop() to stop.

-- Expected trampoline words (148 bytes = 37 words)
local expected = {
    -- Trampoline B at 0x800918B4 (12 words)
    [0x800918B4] = 0x92620001,  -- lbu  $v0, 1($s3)
    [0x800918B8] = 0x92630002,  -- lbu  $v1, 2($s3)
    [0x800918BC] = 0x00021200,  -- sll  $v0, $v0, 8
    [0x800918C0] = 0x00621025,  -- or   $v0, $v1, $v0
    [0x800918C4] = 0x92630003,  -- lbu  $v1, 3($s3)
    [0x800918C8] = 0x00021200,  -- sll  $v0, $v0, 8
    [0x800918CC] = 0x00621025,  -- or   $v0, $v1, $v0
    [0x800918D0] = 0x92630004,  -- lbu  $v1, 4($s3)
    [0x800918D4] = 0x00021200,  -- sll  $v0, $v0, 8
    [0x800918D8] = 0x92640005,  -- lbu  $a0, 5($s3)
    [0x800918DC] = 0x08011E3C,  -- j    0x800478F0
    [0x800918E0] = 0x00000000,  -- nop

    -- Trampoline C at 0x800918E4 (13 words)
    [0x800918E4] = 0x90A20000,  -- lbu  $v0, 0($a1)
    [0x800918E8] = 0x90A30001,  -- lbu  $v1, 1($a1)
    [0x800918EC] = 0x00021200,  -- sll  $v0, $v0, 8
    [0x800918F0] = 0x00621025,  -- or   $v0, $v1, $v0
    [0x800918F4] = 0x90A30002,  -- lbu  $v1, 2($a1)
    [0x800918F8] = 0x00021200,  -- sll  $v0, $v0, 8
    [0x800918FC] = 0x00621025,  -- or   $v0, $v1, $v0
    [0x80091900] = 0x90A30003,  -- lbu  $v1, 3($a1)
    [0x80091904] = 0x00021200,  -- sll  $v0, $v0, 8
    [0x80091908] = 0x00621825,  -- or   $v1, $v1, $v0
    [0x8009190C] = 0x24A20004,  -- addiu $v0, $a1, 4
    [0x80091910] = 0x03E00008,  -- jr   $ra
    [0x80091914] = 0xAC830000,  -- sw   $v1, 0($a0)

    -- Trampoline F at 0x80091918 (12 words)
    [0x80091918] = 0x92020001,  -- lbu  $v0, 1($s0)
    [0x8009191C] = 0x92050002,  -- lbu  $a1, 2($s0)
    [0x80091920] = 0x00021200,  -- sll  $v0, $v0, 8
    [0x80091924] = 0x00A21025,  -- or   $v0, $a1, $v0
    [0x80091928] = 0x92050003,  -- lbu  $a1, 3($s0)
    [0x8009192C] = 0x00021200,  -- sll  $v0, $v0, 8
    [0x80091930] = 0x00A21025,  -- or   $v0, $a1, $v0
    [0x80091934] = 0x92050004,  -- lbu  $a1, 4($s0)
    [0x80091938] = 0x00021200,  -- sll  $v0, $v0, 8
    [0x8009193C] = 0x00A22825,  -- or   $a1, $a1, $v0
    [0x80091940] = 0x08011EFD,  -- j    0x80047BF4
    [0x80091944] = 0x00000000,  -- nop
}

local timer = nil
local check_count = 0
local CHECK_INTERVAL_MS = 100  -- check every 100ms

local function check_trampolines()
    check_count = check_count + 1
    for addr, exp in pairs(expected) do
        local actual = PCSX.readMem32(addr)
        if actual ~= exp then
            print(string.format(
                "\n!!! TRAMPOLINE CORRUPTED at 0x%08X !!!\n" ..
                "  Expected: 0x%08X\n" ..
                "  Found:    0x%08X\n" ..
                "  Check #%d (%.1fs elapsed)\n" ..
                "  Pausing emulation...",
                addr, exp, actual, check_count,
                check_count * CHECK_INTERVAL_MS / 1000
            ))

            -- Dump full trampoline region for diagnosis
            print("\nFull trampoline region dump:")
            print("Trampoline B (0x800918B4):")
            for a = 0x800918B4, 0x800918E0, 4 do
                local v = PCSX.readMem32(a)
                local e = expected[a]
                local status = (v == e) and "OK" or "CORRUPTED"
                print(string.format("  0x%08X: 0x%08X  (expect 0x%08X) %s", a, v, e, status))
            end
            print("Trampoline C (0x800918E4):")
            for a = 0x800918E4, 0x80091914, 4 do
                local v = PCSX.readMem32(a)
                local e = expected[a]
                local status = (v == e) and "OK" or "CORRUPTED"
                print(string.format("  0x%08X: 0x%08X  (expect 0x%08X) %s", a, v, e, status))
            end
            print("Trampoline F (0x80091918):")
            for a = 0x80091918, 0x80091944, 4 do
                local v = PCSX.readMem32(a)
                local e = expected[a]
                local status = (v == e) and "OK" or "CORRUPTED"
                print(string.format("  0x%08X: 0x%08X  (expect 0x%08X) %s", a, v, e, status))
            end

            PCSX.pauseEmulator()
            watch_stop()
            return
        end
    end

    -- Periodic heartbeat every 100 checks (~10s)
    if check_count % 100 == 0 then
        print(string.format("[watchdog] %d checks OK (%.0fs)",
            check_count, check_count * CHECK_INTERVAL_MS / 1000))
    end
end

function watch_start()
    if timer then
        print("Watchdog already running. Call watch_stop() first.")
        return
    end

    -- Verify trampolines are present before starting
    local first = PCSX.readMem32(0x800918B4)
    if first ~= 0x92620001 then
        print(string.format("WARNING: Trampoline B not found at 0x800918B4 (got 0x%08X)", first))
        print("Is the patched Integral binary loaded?")
        return
    end

    check_count = 0
    timer = PCSX.addTimer(CHECK_INTERVAL_MS, check_trampolines, true)
    print(string.format("Watchdog started — checking %d words every %dms",
        37, CHECK_INTERVAL_MS))
    print("Will pause emulation and dump state if any corruption detected.")
    print("Call watch_stop() to disable.")
end

function watch_stop()
    if timer then
        timer:remove()
        timer = nil
        print(string.format("Watchdog stopped after %d checks.", check_count))
    else
        print("Watchdog not running.")
    end
end

print("Trampoline watchdog loaded (Integral).")
print("  watch_start()  — begin monitoring")
print("  watch_stop()   — stop monitoring")
