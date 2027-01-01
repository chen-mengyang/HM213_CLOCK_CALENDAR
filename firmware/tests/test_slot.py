# SPDX-License-Identifier: MIT
"""Check slot 2 packaging using synthetic RAM images. No SDK or board required."""
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from pack_slot import pack, pack_file


def ram(size=0x9BA0, sp=0x07FD4400, pc=0x07FC0511, name=b"HM213-000000\0"):
    return (struct.pack("<II", sp, pc) + name).ljust(size, b"\x55")


class SlotTest(unittest.TestCase):
    def test_header_body_and_padding(self):
        data = ram()
        image = pack(data)
        self.assertEqual(len(image), 0xA000)
        self.assertEqual(struct.unpack_from("<2sBBII", image),
                         (b"pQ", 0xAA, 4, len(data), zlib.crc32(data)))
        self.assertEqual(image[12:64], bytes(52))
        self.assertEqual(image[64:64+len(data)], data)
        self.assertEqual(image[64+len(data):], b"\xff" * 0x420)

    def test_sector_edges(self):
        for n, total in [(0xFC0, 0x1000), (0xFC4, 0x2000), (0xBFC0, 0xC000)]:
            with self.subTest(size=n):
                self.assertEqual(len(pack(ram(n, name=b"HM213-A1B2C3\0"))), total)

    def test_bad_size(self):
        for data in [b"", bytes(7), ram(0xBFC4), ram()[:-1], pack(ram())]:
            with self.subTest(size=len(data)), self.assertRaises(ValueError):
                pack(data)

    def test_bad_vectors(self):
        for data in [ram(sp=0), ram(sp=0x07FD4404), ram(pc=0x07FC0510),
                     ram(pc=0x07FC0001), ram(pc=0x07FC9BA1), ram(pc=0x08000001)]:
            with self.subTest(vectors=data[:8]), self.assertRaises(ValueError):
                pack(data)

    def test_bad_name(self):
        for name in [b"HM42-A1B2C3\0", b"HM213-1234567\0", b"HM213-GGGGGG\0", b""]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                pack(ram(name=name))


class FileTest(unittest.TestCase):
    def setUp(self):
        out = ROOT / "out"
        out.mkdir(exist_ok=True)
        tmp = TemporaryDirectory(dir=out)
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        self.src = folder / "hm213.bin"
        self.flags = folder / "flags.rsp"
        self.dest = folder / "hm213-slot2.bin"
        self.src.write_bytes(ram())
        self.flags.write_text('"-D__DA14585__"\n"-DHM213_PADS=6"', encoding="utf8")

    def test_repeatable_and_source_preserved(self):
        for _ in range(2):
            self.assertEqual(pack_file(self.src), self.dest)
            self.assertEqual(self.dest.read_bytes(), pack(ram()))
            self.assertEqual(self.src.read_bytes(), ram())

    def test_require_six_pad_build(self):
        self.flags.unlink()
        with self.assertRaises(FileNotFoundError):
            pack_file(self.src)
        for flags in ["-DHM213_PADS=6", "-D__DA14585__\n-DHM213_PADS=5",
                      "-D__DA14585__\n-DHM213_PADS=60",
                      "-D__DA14585__\n-DHM213_PADS=6\n-DHM213_PADS=5"]:
            self.flags.write_text(flags, encoding="utf8")
            with self.subTest(flags=flags), self.assertRaises(ValueError):
                pack_file(self.src)
            self.assertFalse(self.dest.exists())

    def test_reject_repacking_and_preserve_existing_output(self):
        self.dest.write_bytes(b"previous")
        self.src.write_bytes(b"bad input")
        for source in [self.src, self.dest]:
            with self.assertRaises(ValueError):
                pack_file(source)
        self.assertEqual(self.dest.read_bytes(), b"previous")
        self.assertEqual(self.src.read_bytes(), b"bad input")


if __name__ == "__main__":
    unittest.main()
