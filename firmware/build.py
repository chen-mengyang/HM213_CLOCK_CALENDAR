"""Build a DA14585 RAM image. Never opens a programmer or modifies the SDK."""
import argparse
import os
import re
import secrets
import shutil
import struct
import subprocess
from urllib.parse import urlsplit
import qrcode
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from xml.etree import ElementTree

HERE = Path(__file__).resolve().parent
DEFAULT_SDK = Path.home() / "e2_studio/workspace/HM42_calendar/DA145xx_SDK/6.0.22.1401"
DEFAULT_BIN = Path("C:/Program Files (x86)/GNU Arm Embedded Toolchain/10 2021.10/bin")
CPU = ["-mcpu=cortex-m0", "-mthumb", "-Os", "-g1", "-ffunction-sections", "-fdata-sections",
       "-fno-unwind-tables", "-fno-strict-aliasing", "-fshort-enums", "-fshort-wchar",
       "-fno-common", "-D__DA14585__", "-D__STACK_SIZE=2048"]


def run(tool, *args):
    exe = "arm-none-eabi-" + tool
    where = os.getenv("ARM_GCC_BIN")
    path = str(Path(where) / exe) if where else shutil.which(exe) or str(DEFAULT_BIN / exe)
    command = [path, *[str(a).replace("\\", "/") for a in args]]
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    message = result.stdout.decode("utf8", "replace")
    if result.returncode:
        raise RuntimeError(message)
    return message


def replace(text, before, after):
    if before not in text:
        raise RuntimeError(f"Expected SDK 6.0.22.1401, missing {before}")
    return text.replace(before, after)


def startup_label(config, name, wechat_qr):
    """Pack the QR modules, without storing private tokens in source or logs."""
    payload = name.encode("ascii")
    if wechat_qr:
        from PIL import Image
        from zxingcpp import BarcodeFormat, read_barcodes
        with Image.open(wechat_qr) as source:
            codes = read_barcodes(source.convert("RGB"))
        if len(codes) != 1 or codes[0].format != BarcodeFormat.QRCode:
            raise ValueError("Expected one square WeChat QR code")
        payload = codes[0].bytes
        uri = urlsplit(payload.decode("ascii"))
        if (uri.scheme not in {"http", "https"} or
                uri.hostname not in {"mp.weixin.qq.com", "weixin.qq.com", "wxaurl.cn"} or
                not uri.path.strip("/") or uri.username or uri.password):
            raise ValueError("Expected a WeChat mini program QR, not a device label or web link")
    # Leave at least four modules of quiet zone on all sides. Never downsample
    # modules or use a fragile single pixel per module on a 104-pixel panel.
    for level in (qrcode.constants.ERROR_CORRECT_M, qrcode.constants.ERROR_CORRECT_L):
        qr = qrcode.QRCode(error_correction=level, border=0)
        qr.add_data(payload, optimize=0)
        qr.make()
        matrix = qr.get_matrix()
        side = len(matrix)
        scale = 104 // (side+8)
        if scale >= 2:
            break
    else:
        raise ValueError("QR too dense for 104 px. Use a shorter WeChat QR or omit --wechat-qr")
    packed = []
    for row in matrix:
        for start in range(0, side, 8):
            packed.append(sum(int(bit) << i for i,bit in enumerate(row[start:start+8])))
    text = (f"#define QR_WECHAT {int(bool(wechat_qr))}\n"
            f"enum {{ QR_SIDE={side}, QR_SCALE={scale} }};\n"
            "static const uint8_t qr[]={" + ",".join(map(str,packed)) + "};\n")
    (config/"label.inc").write_text(text, encoding="ascii")


def configure(sample, out, name, suffix, wechat_qr):
    config = out / "config"
    config.mkdir(exist_ok=True)
    startup_label(config, name, wechat_qr)
    for path in (sample / "src/config").glob("*.h"):
        t = path.read_text(encoding="utf-8-sig")
        if path.name == "user_config.h":
            t = replace(t, "DLG-PRPH", name)
            t = replace(t, "= ARCH_SLEEP_OFF;", "= ARCH_EXT_SLEEP_ON;")
            a = t.index("#define USER_ADVERTISE_DATA ")
            b = t.index("#define USER_ADVERTISE_DATA_LEN", a)
            t = t[:a] + '#define USER_ADVERTISE_DATA ("\\x03\\x03\\x00\\xff")\n' + t[b:]
            # Avoid sharing the demo board's public address if OTP is blank.
            t = replace(t, "USER_CFG_ADDRESS_MODE       APP_CFG_ADDR_PUB",
                        "USER_CFG_ADDRESS_MODE       APP_CFG_ADDR_STATIC")
            mac = bytes.fromhex(suffix)[::-1] + bytes.fromhex("1342DE")
            addr = "{" + ",".join(f"0x{i:02x}" for i in mac) + "}"
            t = replace(t, ".addr = {0x00, 0x00, 0x00, 0x00, 0x00, 0x00}", ".addr = " + addr)
        elif path.name == "da14585_config_advanced.h":
            t = replace(t, "CFG_RET_DATA_SIZE    (2048)", "CFG_RET_DATA_SIZE    (3072)")
        elif path.name == "user_modules_config.h":
            t = re.sub(r"(EXCLUDE_DLG_DISS +)\(0\)", r"\1(1)", t)
        elif path.name == "user_profiles_config.h":
            t = replace(t, "#define CFG_PRF_DISS", "#undef CFG_PRF_DISS")
        (config / path.name).write_text(t, encoding="utf8")
    return config


def startup(sdk, out):
    for stem in ("startup", "ivtable"):
        filename = stem + "_DA14585_586.S"
        t = (sdk / "platform/arch/boot/GCC" / filename).read_text()
        t = t.replace(".section .vectors", '.section .vectors,"a"')
        t = t.replace(".section .isr_impl", '.section .isr_impl,"ax"')
        if stem == "startup":
            # The SDK .lds.S copy table already uses bytes, not words.
            t = replace(t, "lsls     r3, r3, #2", "nop")
        path = out / filename
        path.write_text(t)
        yield path


def device_id(value, path=HERE / ".device-id"):
    """One stable local default per checkout. Explicit IDs never replace it."""
    if value is None:
        if not path.exists():
            with path.open("x", encoding="ascii") as f:
                f.write(secrets.token_hex(3).upper() + "\n")
        value = path.read_text(encoding="ascii").strip()
    if not re.fullmatch("[0-9a-fA-F]{6}", value):
        raise ValueError("--id or .device-id must contain exactly six hexadecimal digits")
    return value.upper()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", type=Path, default=os.getenv("DA145XX_ROOT", DEFAULT_SDK))
    parser.add_argument("--id", help="six hex digits per clock (default: generated once in .device-id)")
    parser.add_argument("--print-id", action="store_true", help="print the clock ID and exit")
    parser.add_argument("--pads", type=int, choices=[5,6], default=6)
    parser.add_argument("--full-only", action="store_true", help="only use the panel's factory full refresh")
    parser.add_argument("--wechat-qr", type=Path, help="private square WeChat preview or release QR image")
    args = parser.parse_args()
    wechat_qr = args.wechat_qr.resolve(strict=True) if args.wechat_qr else None
    root = args.sdk.resolve()
    os.chdir(HERE)
    try:
        suffix = device_id(args.id)
    except ValueError as error:
        parser.error(str(error))
    if args.print_id:
        print(suffix)
        return
    name = "HM213-" + suffix
    if (wechat_qr and wechat_qr.parent.parent.name == ".cache"
            and wechat_qr.parent.name.upper() != name):
        parser.error("The preview belongs to another device. Generate one with -Device " + name)
    sample = root / "projects/target_apps/ble_examples/ble_app_peripheral"
    sdk = root / "sdk"
    uv = sample / "Keil_5"
    project = uv / "ble_app_peripheral.uvprojx"
    if not project.exists():
        parser.error("Set --sdk to the DA145xx_SDK/6.0.22.1401 directory")
    target = next(t for t in ElementTree.parse(project).iter("Target") if t.findtext("TargetName")=="DA14585")
    out = Path("out") / (f"p{args.pads}-{suffix}" + ("-full" if args.full_only else "")
                         + ("-wechat" if wechat_qr else ""))
    out.mkdir(parents=True, exist_ok=True)
    config = configure(sample,out,name,suffix,wechat_qr)
    includes = [Path("src"),config]
    for raw in target.findtext("TargetOption/TargetArmAds/Cads/VariousControls/IncludePath").split(";"):
        directory = (uv / raw.replace("\\", "/")).resolve()
        if directory.is_dir():
            includes.append(directory)
    sources = []
    for entry in target.findall("Groups/Group/Files/File"):
        if entry.findtext("FileOption/CommonProperty/IncludeInBuild")=="0":
            continue
        path = (uv / entry.findtext("FilePath").replace("\\","/")).resolve()
        if path.suffix != ".c" or re.search("531|535|fpga",path.name):
            continue
        if path.name in {"user_peripheral.c","user_custs1_def.c","user_custs1_impl.c","user_periph_setup.c"}:
            continue
        if path.name=="user_custs_config.c":
            (out/path.name).write_bytes(path.read_bytes())
            path = out/path.name
        sources.append(path)
    sources.extend(startup(sdk,out))
    sources.extend(sorted(Path("src").glob("*.c")))
    flags = [*CPU, f"-DHM213_PADS={args.pads}"] + ["-I"+p.as_posix() for p in includes]
    if args.full_only:
        flags.append("-DHM213_FULL_ONLY=1")
    rsp = out/"flags.rsp"
    rsp.write_text("\n".join(f'"{arg}"' for arg in flags),encoding="utf8")

    def compile_one(pair):
        index, path = pair
        obj = out / f"{index:03}-{path.stem}.o"
        extra = []
        if path.suffix == ".c":
            extra = ["-std=gnu11","-include","da1458x_config_basic.h",
                     "-include","da1458x_config_advanced.h","-include","user_config.h"]
        msg = run("gcc","@"+str(rsp),*extra,"-c",path,"-o",obj)
        if msg.strip():
            print(msg)
        return obj

    with ThreadPoolExecutor(6) as pool:
        objects = list(pool.map(compile_one,enumerate(sources)))
    ld = sdk/"common_project_files/ldscripts/ldscript_DA14585_586.lds.S"
    script = out/"layout.ld"
    run("gcc","@"+str(rsp),"-E","-P",ld,"-o",script)
    text = replace(script.read_text(), "__StackTop = ORIGIN(LR_IROM3) + LENGTH(LR_IROM3);",
                   "__StackTop = (ORIGIN(LR_IROM3) + LENGTH(LR_IROM3)) & ~7;")
    script.write_text(replace(text, ".bss :", ".bss (NOLOAD) :"))
    elf, binary = out/"hm213.elf",out/"hm213.bin"
    print(run("gcc",*CPU,"-nostartfiles","--specs=nano.specs","--specs=nosys.specs",
              f"-Wl,--no-wchar-size-warning,--gc-sections,-Map={out}/hm213.map,--defsym=_start=main",
              "-L"+str(sdk/"common_project_files/misc"),"-T",script,*objects,
              sdk/"platform/system_library/output/Keil_5/da14585_586.lib","-o",elf))
    run("objcopy","-O","binary",elf,binary)
    raw = binary.read_bytes()
    sp,pc = struct.unpack_from("<II",raw)
    if not (0x07fc9000<=sp<0x07fd7000 and sp%8==0 and 0x07fc0110<pc<0x07fc0000+len(raw) and pc&1):
        raise RuntimeError("Bad RAM vectors")
    if name.encode() not in raw or len(raw)>0xc000:
        raise RuntimeError("Unexpected name or RAM image size")
    print(run("size",elf).strip())
    print(f"{name}, {len(raw)} bytes, SP={sp:#x} PC={pc:#x}, RAM image: {binary}")


if __name__ == "__main__":
    main()
