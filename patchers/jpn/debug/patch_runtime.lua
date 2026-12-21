-- Runtime patch for MGS1 JPN (SLPM_861.11) via PCSX-Redux Lua
-- Writes trampoline code and patches jump sites directly in RAM.
-- Run after CRT0 finishes but before any radio calls.
--
-- Trampolines are placed at 0x80080190 (dead code in text segment).
-- No infrastructure patches needed — text segment is never cleared.
--
-- Usage in PCSX-Redux: Load this script from the Lua console,
-- then call apply_patch() when the game is paused at a suitable point.

local function write32(addr, value)
    PCSX.writeMem32(addr, value)
end

local function read32(addr)
    return PCSX.readMem32(addr)
end

function apply_patch()
    print("=== MGS1 JPN 4-byte codec size patch ===")

    -- Verify we're patching the right binary
    local check = read32(0x800486E0)
    if check ~= 0x26710003 then
        -- Maybe already patched?
        if check == 0x26710005 then
            print("Already patched!")
            return
        end
        print(string.format("ERROR: unexpected value at 0x800486E0: 0x%08X", check))
        print("Is the JPN binary (SLPM_861.11) loaded?")
        return
    end

    -- =====================================================================
    -- Trampoline B — 4-byte block header size read (48 bytes at 0x80080190)
    -- =====================================================================
    write32(0x80080190, 0x92620001)  -- lbu  $v0, 1($s3)
    write32(0x80080194, 0x92630002)  -- lbu  $v1, 2($s3)
    write32(0x80080198, 0x00021200)  -- sll  $v0, $v0, 8
    write32(0x8008019C, 0x00621025)  -- or   $v0, $v1, $v0
    write32(0x800801A0, 0x92630003)  -- lbu  $v1, 3($s3)
    write32(0x800801A4, 0x00021200)  -- sll  $v0, $v0, 8
    write32(0x800801A8, 0x00621025)  -- or   $v0, $v1, $v0
    write32(0x800801AC, 0x92630004)  -- lbu  $v1, 4($s3)
    write32(0x800801B0, 0x00021200)  -- sll  $v0, $v0, 8
    write32(0x800801B4, 0x92640005)  -- lbu  $a0, 5($s3)
    write32(0x800801B8, 0x080121C0)  -- j    0x80048700
    write32(0x800801BC, 0x00000000)  -- nop
    print("  Trampoline B written at 0x80080190")

    -- =====================================================================
    -- Trampoline C — read_dword function (52 bytes at 0x800801C0)
    -- =====================================================================
    write32(0x800801C0, 0x90A20000)  -- lbu  $v0, 0($a1)
    write32(0x800801C4, 0x90A30001)  -- lbu  $v1, 1($a1)
    write32(0x800801C8, 0x00021200)  -- sll  $v0, $v0, 8
    write32(0x800801CC, 0x00621025)  -- or   $v0, $v1, $v0
    write32(0x800801D0, 0x90A30002)  -- lbu  $v1, 2($a1)
    write32(0x800801D4, 0x00021200)  -- sll  $v0, $v0, 8
    write32(0x800801D8, 0x00621025)  -- or   $v0, $v1, $v0
    write32(0x800801DC, 0x90A30003)  -- lbu  $v1, 3($a1)
    write32(0x800801E0, 0x00021200)  -- sll  $v0, $v0, 8
    write32(0x800801E4, 0x00621825)  -- or   $v1, $v1, $v0
    write32(0x800801E8, 0x24A20004)  -- addiu $v0, $a1, 4
    write32(0x800801EC, 0x03E00008)  -- jr   $ra
    write32(0x800801F0, 0xAC830000)  -- sw   $v1, 0($a0)  (delay slot)
    print("  Trampoline C written at 0x800801C0")

    -- =====================================================================
    -- Trampoline F — 4-byte font offset read (48 bytes at 0x800801F4)
    -- =====================================================================
    write32(0x800801F4, 0x92020001)  -- lbu  $v0, 1($s0)
    write32(0x800801F8, 0x92050002)  -- lbu  $a1, 2($s0)
    write32(0x800801FC, 0x00021200)  -- sll  $v0, $v0, 8
    write32(0x80080200, 0x00A21025)  -- or   $v0, $a1, $v0
    write32(0x80080204, 0x92050003)  -- lbu  $a1, 3($s0)
    write32(0x80080208, 0x00021200)  -- sll  $v0, $v0, 8
    write32(0x8008020C, 0x00A21025)  -- or   $v0, $a1, $v0
    write32(0x80080210, 0x92050004)  -- lbu  $a1, 4($s0)
    write32(0x80080214, 0x00021200)  -- sll  $v0, $v0, 8
    write32(0x80080218, 0x00A22825)  -- or   $a1, $a1, $v0
    write32(0x8008021C, 0x08012283)  -- j    0x80048A0C
    write32(0x80080220, 0x00000000)  -- nop
    print("  Trampoline F written at 0x800801F4")

    -- =====================================================================
    -- Patch sites — redirect to trampolines
    -- =====================================================================

    -- Patch A: ptr offset pScript+3 → pScript+5
    write32(0x800486E0, 0x26710005)
    print("  Patch A applied (ptr offset +5)")

    -- Patch B: j trampoline_B
    write32(0x800486F0, 0x08020064)  -- j 0x80080190
    write32(0x800486F4, 0x00000000)  -- nop
    print("  Patch B applied (j trampoline_B)")

    -- Patch C: jal read_dword
    write32(0x8004871C, 0x0C200070)  -- jal 0x800801C0
    print("  Patch C applied (jal read_dword)")

    -- Patch D: advance size-2 → size-4
    write32(0x80048858, 0x2442FFFC)
    print("  Patch D applied (advance -4)")

    -- Patch E: jal read_dword (radio_moveToNext)
    write32(0x800486A0, 0x0C200070)  -- jal 0x800801C0
    print("  Patch E applied (jal read_dword)")

    -- Patch F: j trampoline_F
    write32(0x800489FC, 0x0802007D)  -- j 0x800801F4
    write32(0x80048A00, 0x00000000)  -- nop
    print("  Patch F applied (j trampoline_F)")

    print()
    print("All patches applied! Safe to resume.")
    print("Verify: x/12xw 0x80080190  (should show trampoline B)")
end

print("MGS1 JPN patch loaded. Call apply_patch() when game is paused.")
