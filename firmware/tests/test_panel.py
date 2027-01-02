"""Exercise the linked ARM driver, including SPI edges, without a board.

Requires pyelftools and unicorn. Without arguments use the local six-pad
label build, as in test_clock.py. Pass ELF paths for other configurations.
"""
from pathlib import Path
import sys
from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_MCLASS, UC_MODE_THUMB
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import (
    UC_ARM_REG_SP, UC_ARM_REG_PC, UC_ARM_REG_LR,
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
)


class Board:
    base, done = 0x07FC0000, 0x07FDF000
    cs, power = 0x21, 0x23

    def __init__(self, path, width=70, dummy=False, tail=0, fault=None):
        flags = path.with_name("flags.rsp").read_text()
        self.six = "HM213_PADS=6" in flags
        self.awake = False
        self.sleep_events = []
        if "HM213_PADS=6" in flags:
            self.busy, self.rst, self.dc, self.clk, self.din = 0x20, 7, 5, 0, 6
        else:
            assert "HM213_PADS=5" in flags
            self.busy, self.rst, self.dc, self.clk, self.din = 0x11, 0x10, 7, 1, 0x20
        self.full_only = "HM213_FULL_ONLY=1" in flags
        self.width, self.dummy, self.tail, self.fault = width, dummy, tail, fault
        self.previous = None
        self.reading = False
        self.probes = []
        self.probe_pulls = []
        self.uc = uc = Uc(UC_ARCH_ARM, UC_MODE_MCLASS | UC_MODE_THUMB)
        uc.mem_map(self.base, 0x20000)
        uc.mem_map(0x50003000, 4096)
        with path.open("rb") as f:
            elf = ELFFile(f)
            self.sym = {s.name: s["st_value"] for s in
                        elf.get_section_by_name(".symtab").iter_symbols()}
            for section in elf.iter_sections():
                addr = section["sh_addr"]
                if self.base <= addr < self.done and section["sh_flags"] & 2:
                    uc.mem_write(addr, section.data())
        self.timer = None
        self.refuse_timer = False
        self.pins = {}
        self.temp = 0x1710
        self.cs_bytes = []
        self.words = []
        self.mode = "normal"
        self.ticks = self.release = 0
        # The DA14585 linker resolves memcmp to its on-chip ROM.
        if self.sym.get("memcmp", self.base) < self.base:
            address = self.sym["memcmp"] & ~1
            uc.mem_map(address & ~4095, 4096)
            uc.hook_add(UC_HOOK_CODE, self.sdk, "memcmp", address, address)
        for name in ("app_easy_timer", "GPIO_SetActive", "GPIO_SetInactive",
                     "GPIO_GetPinStatus", "GPIO_ConfigurePin"):
            addr = self.sym[name] & ~1
            uc.hook_add(UC_HOOK_CODE, self.sdk, name, addr, addr)
        if self.six:
            for name in ("arch_force_active_mode", "arch_restore_sleep_mode"):
                addr = self.sym[name] & ~1
                uc.hook_add(UC_HOOK_CODE, self.sdk, name, addr, addr)
        uc.hook_add(UC_HOOK_MEM_WRITE, self.spi, None, 0x50003000, 0x5000305f)
        self.call("panel_pads")
        assert not self.pins[self.power] and not self.pins[self.rst]

    def begin_read(self, pull):
        """The controller, not the host, must be driving the shared data pin."""
        assert not self.reading
        self.reading = True
        self.bit = 0
        floating = 0xff if pull == 0x100 else 0
        if self.cs_bytes == [0x1b]:
            self.reply = (self.temp.to_bytes(2, "big") if self.temp is not None
                          else bytes([floating]) * 2)
            return
        assert self.cs_bytes == [0x33] and self.words[-1][0] == 0x32
        marker = bytes(self.words[-1][1])
        assert len(marker) == 100 and marker[:50] == bytes(50)
        self.probes.append(marker)
        self.probe_pulls.append(pull)
        # Respond to the actual bytes shifted in by the firmware. A wrong
        # width on the second pass must invalidate an otherwise good probe.
        width = self.width
        if self.fault == "inconsistent" and len(self.probes) == 2:
            width = 100 if width == 70 else 70
        response = bytearray([0xff] if self.dummy else [])
        response.extend(marker[:width])
        if self.tail == "registers":
            # Six-pad 0x33 trace before the temperature/OTP load.
            response.extend(bytes.fromhex("19 41 a8 32 30 0a"))
            response.extend([0x21] * (101 - len(response)))
            if self.fault == "changed_register":
                response[71] ^= 1
            elif self.fault == "changed_last":
                response[-1] ^= 1
            elif self.fault == "different_tail" and len(self.probes) == 2:
                response[70:] = bytes(31)
        else:
            response.extend([self.tail] * (101 - len(response)))
        if self.fault == "floating":
            response[:] = bytes([floating]) * 101
        elif self.fault == "corrupt":
            response[32] ^= 0x40
        elif self.fault == "mixed_tail":
            response[89] ^= 0xff
        self.reply = response

    def sdk(self, uc, pc, size, name):
        a, b = uc.reg_read(UC_ARM_REG_R0), uc.reg_read(UC_ARM_REG_R1)
        out = 0
        if name == "arch_force_active_mode":
            assert not self.awake and not self.pins[self.power]
            self.awake = True
            self.sleep_events.append("lock")
        elif name == "arch_restore_sleep_mode":
            assert self.awake and not self.pins[self.power]
            self.awake = False
            self.sleep_events.append("release")
        elif name == "memcmp":
            n = uc.reg_read(UC_ARM_REG_R2)
            out = uc.mem_read(a, n) != uc.mem_read(b, n)
        elif name == "app_easy_timer":
            assert self.awake == self.six
            assert self.timer is None and 0 < a <= 5
            if not self.refuse_timer:
                self.timer, out = (a, b), 1
        else:
            pin = (a << 4) | b
            assert pin in {self.busy, self.clk, self.din, self.dc,
                           self.rst, self.cs, self.power}, hex(pin)
            if name == "GPIO_GetPinStatus":
                if pin == self.busy:
                    out = self.ticks < self.release
                else:
                    assert pin == self.din and self.reading
                    assert not self.pins[self.cs] and self.pins[self.dc]
                    out = (self.reply[self.bit // 8] >> (7 - self.bit % 8)) & 1
                    self.bit += 1
            elif name == "GPIO_ConfigurePin":
                mode = uc.reg_read(UC_ARM_REG_R2)
                if pin == self.busy:
                    assert mode == 0x200
                elif pin == self.din and mode != 0x300:
                    self.begin_read(mode)
                else:
                    assert mode == 0x300
                    if pin == self.din and self.reading:
                        assert self.bit == len(self.reply) * 8
                        self.reading = False
                    self.pins[pin] = uc.mem_read(uc.reg_read(UC_ARM_REG_SP), 1)[0]
            else:
                level = name == "GPIO_SetActive"
                self.pins[pin] = level
                if pin == self.cs:
                    if not level:
                        self.is_data = self.pins[self.dc]
                        self.nbits = self.byte = 0
                        self.cs_bytes.clear()
                    else:
                        assert self.nbits == 0
                        if self.is_data:
                            self.words[-1][1].extend(self.cs_bytes)
                        else:
                            assert len(self.cs_bytes) == 1
                            self.words.append((self.cs_bytes[0], bytearray()))
                            if self.cs_bytes[0] == 0x20 and self.words[-2][1] in (b'\xc7', b'\xf7'):
                                delay = {"normal": 20, "stuck": 9999, "missing": 0}[self.mode]
                                self.release = self.ticks + delay
        uc.reg_write(UC_ARM_REG_R0, int(out))
        uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

    def spi(self, uc, access, addr, size, mask, user):
        assert size == 2 and not self.pins[self.cs]
        assert self.pins[self.rst] and self.pins[self.power]
        assert mask and mask & (mask - 1) == 0
        offset = addr - 0x50003000
        pin = ((offset // 32) << 4) + mask.bit_length() - 1
        assert pin in (self.clk, self.din) and offset % 32 in (2, 4)
        if self.reading:
            assert pin == self.clk
            return
        self.pins[pin] = offset % 32 == 2
        if pin == self.clk and self.pins[pin]:
            self.byte = (self.byte << 1) | self.pins[self.din]
            self.nbits += 1
            if self.nbits == 8:
                self.cs_bytes.append(self.byte)
                self.byte = self.nbits = 0

    def call(self, fn, a=0, b=0):
        if isinstance(fn, str):
            fn = self.sym[fn]
        uc = self.uc
        uc.reg_write(UC_ARM_REG_SP, self.sym["__StackTop"])
        uc.reg_write(UC_ARM_REG_LR, self.done | 1)
        uc.reg_write(UC_ARM_REG_R0, a)
        uc.reg_write(UC_ARM_REG_R1, b)
        uc.emu_start(fn | 1, self.done, count=300000)
        assert uc.reg_read(UC_ARM_REG_PC) == self.done
        x = uc.reg_read(UC_ARM_REG_R0)
        return x if x < 2**31 else x - 2**32

    def draw(self, image, *, full=False, differential=False, probe=False,
             unchanged=False, failed=False):
        self.words.clear()
        self.sleep_events.clear()
        self.probes.clear()
        self.probe_pulls.clear()
        self.uc.mem_write(self.sym["frame"], bytes(image))
        assert self.call("panel_draw", self.sym["frame"], full)
        if self.timer:
            assert not self.call("panel_draw", self.sym["frame"], True)
        start = self.ticks
        while self.timer:
            assert self.awake == self.six
            assert self.call("panel_busy") and self.pins[self.power]
            ticks, fn = self.timer
            self.ticks += ticks
            self.timer = None
            assert self.ticks - start < 2200
            self.call("panel_pads")  # simulate peripheral restoration
            self.call(fn)
        assert not self.call("panel_busy") and not self.pins[self.power]
        assert not self.awake
        assert self.sleep_events == (["lock", "release"] if self.six and not unchanged else [])
        assert self.call("panel_ok") == (not failed)
        assert not self.reading
        ops = [op for op, _ in self.words]
        assert not {0x2a, 0x30, 0x36, 0x39}.intersection(ops)
        if self.full_only:
            assert not {0x26, 0x32, 0x33}.intersection(ops)
        if unchanged:
            assert not self.words and self.previous == image
            return
        if failed and not self.words:
            return  # stuck before software reset

        commands = dict(self.words)
        assert commands[0x01] == bytes([211, 0, 0])
        assert commands.get(0x0f, bytes(2)) == bytes(2)
        assert commands[0x44] == bytes([0, 12])
        assert commands[0x45] == bytes([0, 0, 211, 0])
        assert ops.count(0x24) == 1 and commands[0x24] == image
        if self.six:
            assert commands[0x2b] == bytes.fromhex("04 63")
            assert commands[0x0c] == bytes.fromhex("8b 9c 96 0f")
        else:
            assert 0x2b not in commands and 0x0c not in commands
        drive_mode = b'\xf7' if self.six and not differential else b'\xc7'
        assert [b for op, b in self.words if op == 0x22] == [b'\xb1', drive_mode]
        load, drive = [i for i, op in enumerate(ops) if op == 0x22]
        assert ops[load+1] == ops[drive+1] == 0x20 and ops.count(0x20) == 2
        assert load < ops.index(0x24) < drive

        # Never drive the probe pattern, including after an inconclusive read.
        before = [op for op in ops[:load] if op in (0x32, 0x33)]
        assert before == [0x32, 0x33] * len(self.probes)
        assert bool(self.probes) == probe
        if probe:
            assert 1 <= len(self.probes) <= 2
            if differential or self.fault == "inconsistent":
                assert len(set(self.probes)) == 2
                assert set(self.probe_pulls) == {0x100, 0x200}
        else:
            assert 0x33 not in ops
        assert 0x33 not in ops[load:]
        for index, op in enumerate(ops):
            if op in (0x24, 0x26):
                assert self.words[index-2:index] == [(0x4e, b'\0'), (0x4f, b'\0\0')]
        if differential:
            assert not full and not self.full_only
            assert commands[0x21] == b'\0' and commands[0x3c] == b'\x80'
            assert ops.count(0x26) == 1 and commands[0x26] == self.previous
            assert load < ops.index(0x26) < ops.index(0x24) < drive
            assert ops[load:drive].count(0x32) == 1
            # Both unchanged pixel states, VCOM and unused groups stay idle.
            groups = self.width // 10
            expected = bytearray(self.width)
            expected[groups], expected[2*groups], expected[5*groups] = 0x80, 0x40, 10
            assert commands[0x32] == expected
        else:
            assert commands[0x21] == b'\x40'
            assert commands[0x3c] == (b'\x05' if self.six else b'\x01')
            assert 0x26 not in ops and 0x32 not in ops[load:]
        if not failed:
            assert self.words[-1] == (0x10, b'\x01')
            self.previous = bytes(image)


def exercise(path, **options):
    b = Board(path, **options)
    image = bytearray((i * 71) % 256 for i in range(2756))
    assert b.call("panel_temperature") == -128 and not b.call("panel_draw")
    b.draw(image)
    assert b.call("panel_temperature") == 23
    b.draw(image, unchanged=True)
    diff = not b.full_only and b.fault is None
    image[-1] ^= 1
    b.draw(image, differential=diff, probe=not b.full_only)
    if b.fault:
        image[81] ^= 2
        b.draw(image)  # failed probe is cached until reboot
        return
    b.temp = 0xfc80
    image[0] ^= 128
    b.draw(image, differential=diff)
    assert b.call("panel_temperature") == -4
    if options:
        return
    b.temp = None
    b.draw(image, full=True)
    assert b.call("panel_temperature") == -128
    b.temp = 0x1700
    if diff:
        # The app requests a full paint on the half-hour. The driver must
        # never force an earlier full refresh on an arbitrary frame count.
        for minute in range(1, 30):
            image[(4 + minute) * 13 + 4] ^= 0x80
            b.draw(image, differential=True)
        image[41] ^= 4
        b.draw(image, full=True)
    b.release = b.ticks + 200  # stuck during reset
    b.draw(image, full=True, failed=True)
    assert not b.words
    b.release = 0
    b.draw(image)
    for failure in ("missing", "stuck"):
        image[700] ^= 1
        b.mode = failure
        b.draw(image, differential=diff, failed=True)
        b.release, b.mode = 0, "normal"
        b.draw(image)
    b.refuse_timer = True
    b.sleep_events.clear()
    assert not b.call("panel_draw", b.sym["frame"], True)
    assert not b.call("panel_busy") and not b.pins[b.power]
    assert not b.awake and b.sleep_events == (["lock", "release"] if b.six else [])


def check(path):
    exercise(path)
    if "HM213_FULL_ONLY=1" not in path.with_name("flags.rsp").read_text():
        exercise(path, width=70, dummy=True, tail=0xff)
        exercise(path, width=100)
        exercise(path, width=100, dummy=True)
        if "HM213_PADS=6" in path.with_name("flags.rsp").read_text():
            exercise(path, tail="registers")
            for fault in ("changed_register", "changed_last", "different_tail"):
                exercise(path, tail="registers", fault=fault)
            exercise(path, tail="registers", dummy=True, fault="unexpected_dummy")
        else:
            exercise(path, tail="registers", fault="wrong_board")
        for fault in ("inconsistent", "floating", "corrupt", "mixed_tail"):
            exercise(path, fault=fault)
    print(path.parent.name, "panel simulation passed")


if __name__ == "__main__":
    builds = [Path(arg) for arg in sys.argv[1:]]
    if not builds:
        root = Path(__file__).resolve().parents[1]
        builds = [root / "out/p6-auto/hm213.elf"]
    for elf in builds:
        check(elf)
