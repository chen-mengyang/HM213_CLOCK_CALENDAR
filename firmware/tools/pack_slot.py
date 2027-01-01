# SPDX-License-Identifier: MIT
"""Pack an HM213 RAM build for slot 2 of the known six-pad dual-image layout.

This offline tool cannot identify a physical board or check its bootloader.
The output contains one application slot, never the bootloader or a full flash.
"""
import argparse
from pathlib import Path
import re
import struct
from tempfile import TemporaryDirectory
import zlib

HEADER = struct.Struct("<2sBBII52x")
SECTOR = 0x1000
LIMIT = 0xC000
RAM = 0x07FC0000


def pack(data: bytes) -> bytes:
    """Wrap the RAM image, then fill the final sector with erased bytes."""
    if not 8 <= len(data) <= LIMIT - HEADER.size or len(data) % 4:
        raise ValueError("Expected a word-aligned RAM image that fits in slot 2")
    sp, pc = struct.unpack_from("<II", data)
    if sp != 0x07FD4400 or not (pc & 1 and RAM + 0x110 < pc < RAM + len(data)):
        raise ValueError("Unexpected HM213 stack pointer or Thumb reset vector")
    if not re.search(rb"HM213-[0-9A-F]{6}\0", data):
        raise ValueError("Missing HM213 device name")
    # Image ID 4 belongs to this layout. The bootloader checks only the
    # unpadded application bytes against the length and CRC in the header.
    header = HEADER.pack(b"pQ", 0xAA, 4, len(data), zlib.crc32(data))
    image = header + data
    return image + b"\xff" * (-len(image) % SECTOR)


def pack_file(source: Path) -> Path:
    if source.name != "hm213.bin":
        raise ValueError("Pass the hm213.bin produced by build.py")
    flags = source.with_name("flags.rsp").read_text(encoding="utf8").splitlines()
    flags = [line.strip().strip('"') for line in flags]
    pads = [f for f in flags if f.startswith(("-DHM213_PADS", "-UHM213_PADS"))]
    if pads != ["-DHM213_PADS=6"] or "-D__DA14585__" not in flags:
        raise ValueError("Expected a six-pad DA14585 build in flags.rsp")
    output = source.with_name("hm213-slot2.bin")
    if output.is_symlink() or (output.exists() and output.samefile(source)):
        raise ValueError("Unsafe slot output path")
    data = source.read_bytes()
    image = pack(data)
    # Publish only a complete image, including when a previous build exists.
    with TemporaryDirectory(dir=source.parent) as temp:
        path = Path(temp) / output.name
        path.write_bytes(image)
        path.replace(output)
    print(f"RAM: {len(data)} bytes, CRC32 {zlib.crc32(data):08X}")
    print(f"Slot 2: {len(image):#x} bytes, CRC32 {zlib.crc32(image):08X}, {output}")
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="hm213.bin next to its flags.rsp")
    args = parser.parse_args()
    try:
        pack_file(args.source)
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
