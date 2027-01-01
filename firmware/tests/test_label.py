"""Check startup code packing with synthetic input. Never fetch a URL or use a live token."""
import re
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import qrcode
from PIL import Image
from zxingcpp import read_barcodes

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from build import device_id, startup_label

name = "HM213-A1B2C3"


def unpack(folder, expected, direct):
    text = (folder/"label.inc").read_text("ascii")
    assert f"#define QR_WECHAT {int(direct)}" in text
    side, scale = map(int, re.search(r"QR_SIDE=(\d+), QR_SCALE=(\d+)",text).groups())
    assert scale >= 2 and (side+8)*scale <= 104
    stride = (side+7)//8
    data = bytes(map(int,text.split("qr[]={")[1].split("}")[0].split(",")))
    assert len(data) == stride*side
    tile = Image.new("L",(side+8,side+8),255)
    for y in range(side):
        for x in range(side):
            if data[stride*y+x//8] & (1 << (x%8)):
                tile.putpixel((x+4,y+4),0)
    size=tile.width*scale
    tags=read_barcodes(tile.resize((size,size),Image.Resampling.NEAREST))
    assert len(tags)==1 and tags[0].bytes==expected


with TemporaryDirectory() as temp:
    base=Path(temp)
    path=base/".device-id"
    generated=device_id(None,path)
    assert re.fullmatch("[0-9A-F]{6}",generated)
    assert device_id("a1b2c3",path)=="A1B2C3"
    assert device_id(None,path)==generated
    for bad_id in ["", "12345", "HM213-A1B2C3", "12345G", "1234567"]:
        try:
            device_id(bad_id,path)
        except ValueError:
            continue
        raise AssertionError("Invalid device ID accepted")
    startup_label(base,name,None)
    unpack(base,name.encode(),False)
    png=base/"input.png"
    for n in [34,65]:
        payload=b"https://mp.weixin.qq.com/a/"+b"b"*n
        qrcode.make(payload).save(png)
        startup_label(base,name,png)
        unpack(base,payload,True)
    for bad in [name,"https://invalid.example/x","https://mp.weixin.qq.com.invalid.example/x",
                "https://mp.weixin.qq.com/"+("a"*180), "https://mp.weixin.qq.com/"]:
        qrcode.make(bad).save(png)
        try:
            startup_label(base,name,png)
        except ValueError:
            continue
        raise AssertionError("Unexpected QR accepted")
    Image.new("L",(230,230),255).save(png)
    try:
        startup_label(base,name,png)
    except ValueError:
        pass
    else:
        raise AssertionError("Blank image accepted")
print("Startup QR round-trip, quiet zone, wrong hosts, bad images and density limits passed")
