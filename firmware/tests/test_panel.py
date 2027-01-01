"""Exercise the linked ARM driver, including SPI edges, without a board.

Requires pyelftools and unicorn. Build first, then run this script without
arguments for every out/*/hm213.elf, or pass one or more ELF paths.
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

    def __init__(self, path):
        flags = path.with_name("flags.rsp").read_text()
        if "HM213_PADS=6" in flags:
            self.busy, self.rst, self.dc, self.clk, self.din = 0x20, 7, 5, 0, 6
        else:
            assert "HM213_PADS=5" in flags
            self.busy, self.rst, self.dc, self.clk, self.din = 0x11, 0x10, 7, 1, 0x20
        self.full_only = "HM213_BAND_ROWS=212" in flags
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
        if self.sym["memcmp"] < self.base:
            address = self.sym["memcmp"] & ~1
            uc.mem_map(address & ~4095, 4096)
            uc.hook_add(UC_HOOK_CODE, self.sdk, "memcmp", address, address)
        for name in ("app_easy_timer", "GPIO_SetActive", "GPIO_SetInactive",
                     "GPIO_GetPinStatus", "GPIO_ConfigurePin"):
            addr = self.sym[name] & ~1
            uc.hook_add(UC_HOOK_CODE, self.sdk, name, addr, addr)
        uc.hook_add(UC_HOOK_MEM_WRITE, self.spi, None, 0x50003000, 0x5000305f)
        self.call("panel_pads")
        assert not self.pins[self.power] and not self.pins[self.rst]

    def sdk(self, uc, pc, size, name):
        a, b = uc.reg_read(UC_ARM_REG_R0), uc.reg_read(UC_ARM_REG_R1)
        out = 0
        if name == "memcmp":
            n = uc.reg_read(UC_ARM_REG_R2)
            out = uc.mem_read(a, n) != uc.mem_read(b, n)
        elif name == "app_easy_timer":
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
                    assert pin == self.din and self.cs_bytes == [0x1b]
                    value = self.temp
                    if value is None:
                        value = 0xffff if self.pull == 0x100 else 0
                    out = (value >> self.bit) & 1
                    self.bit -= 1
            elif name == "GPIO_ConfigurePin":
                mode = uc.reg_read(UC_ARM_REG_R2)
                if pin == self.busy:
                    assert mode == 0x200
                elif pin == self.din and mode != 0x300:
                    self.pull, self.bit = mode, 15
                else:
                    assert mode == 0x300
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
                            if self.cs_bytes[0] == 0x20 and self.words[-2][1] == b'\xc7':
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

    def draw(self, image, full=False, expected=True):
        self.words.clear()
        self.uc.mem_write(self.sym["frame"], bytes(image))
        assert self.call("panel_draw", self.sym["frame"], full)
        if self.timer:
            assert not self.call("panel_draw", self.sym["frame"], True)
        start = self.ticks
        while self.timer:
            assert self.call("panel_busy") and self.pins[self.power]
            ticks, fn = self.timer
            self.ticks += ticks
            self.timer = None
            assert self.ticks - start < 2200
            self.call("panel_pads")  # simulate peripheral restoration
            self.call(fn)
        assert not self.call("panel_busy") and not self.pins[self.power]
        assert self.call("panel_ok") == expected
        if self.words and expected:
            commands = dict(self.words)
            assert not ({0x30, 0x32, 0x36, 0x39, 0x26} & commands.keys())
            assert commands[0x24] == image
            assert [b for op, b in self.words if op == 0x22] == [b'\xb1', b'\xc7']
            assert self.words[-1] == (0x10, b'\x01')
            first, count = commands[0x0f][0], commands[1][0] + 1
            assert 16 <= count <= 212 and first + count <= 212
            return first, count


def check(path):
    b = Board(path)
    image = bytearray((i * 71) % 256 for i in range(2756))
    entire = (0, 212)
    assert b.call("panel_temperature") == -128 and not b.call("panel_draw")
    assert b.draw(image) == entire
    assert b.call("panel_temperature") == 23
    assert b.draw(image) is None and not b.words
    b.temp = 0xfc80
    image[-1] ^= 1
    first, count = b.draw(image)
    assert first + count == 212 and (count == 212) == b.full_only
    assert b.call("panel_temperature") == -4
    b.temp = None
    image[0] ^= 128
    assert b.draw(image)[0] == 0 and b.call("panel_temperature") == -128
    assert b.draw(image, full=True) == entire
    if not b.full_only:
        for i in range(8):
            row = 40 + 15 * i
            image[row * 13] ^= 0x80
            start, count = b.draw(image)
            assert start <= row < start + count and count < 212
        image[41] ^= 4
        assert b.draw(image) == entire
    b.release = b.ticks + 200  # stuck during reset
    b.draw(image, full=True, expected=False)
    assert not b.words
    b.release = 0
    assert b.draw(image) == entire
    for failure in ("missing", "stuck"):
        image[700] ^= 1
        b.mode = failure
        b.draw(image, expected=False)
        b.release, b.mode = 0, "normal"
        assert b.draw(image) == entire
    b.refuse_timer = True
    assert not b.call("panel_draw", b.sym["frame"], True)
    assert not b.call("panel_busy") and not b.pins[b.power]
    print(path.parent.name, "panel simulation passed")


if __name__ == "__main__":
    builds = [Path(arg) for arg in sys.argv[1:]] or sorted(
        (Path(__file__).resolve().parents[1] / "out").glob("*/hm213.elf"))
    if not builds:
        raise SystemExit("Run build.py before the panel tests")
    for elf in builds:
        check(elf)
