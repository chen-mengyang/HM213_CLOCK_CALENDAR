"""Run linked Cortex-M0 timekeeping and rendering routines, not a Python redraw."""
import argparse
import json
import re
import struct
import subprocess
from datetime import date, timedelta
from pathlib import Path
from elftools.elf.elffile import ELFFile
from PIL import Image
from zxingcpp import read_barcodes
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_MCLASS, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ
from unicorn.arm_const import (UC_ARM_REG_PC, UC_ARM_REG_LR, UC_ARM_REG_SP,
                               UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)

base = 0x07fc0000
stop = base + 0x1f000
scratch = base + 0x1c000
here = Path(__file__).resolve().parents[1]
args = argparse.ArgumentParser()
args.add_argument("--elf", type=Path)
args.add_argument("--wechat", type=Path, help="optional hm_epaper_wechat source root")
args.add_argument("--wechat-qr", type=Path, help="original WeChat QR used to build this ELF")
opts = args.parse_args()
elf = opts.elf or here/"out/p6-auto/hm213.elf"
uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
uc.mem_map(base,0x20000)
with elf.open("rb") as f:
    exe = ELFFile(f)
    syms = {s.name:s["st_value"] for s in exe.get_section_by_name(".symtab").iter_symbols()}
    for section in exe.iter_sections():
        address = section["sh_addr"]
        if base <= address < stop and section["sh_flags"] & 2:
            uc.mem_write(address,section.data())


def division(cpu, pc, size, signed):
    def number(reg):
        n=cpu.reg_read(reg)
        return n-2**32 if signed and n>=2**31 else n
    a,b = number(UC_ARM_REG_R0),number(UC_ARM_REG_R1)
    q=int(a/b)
    cpu.reg_write(UC_ARM_REG_R0,q & 0xffffffff)
    cpu.reg_write(UC_ARM_REG_R1,(a-q*b) & 0xffffffff)
    cpu.reg_write(UC_ARM_REG_PC,cpu.reg_read(UC_ARM_REG_LR))


# The SDK links the two divide routines to addresses in the physical chip's ROM.
uc.mem_map(0x07f00000,0x20000)
for symbol,signed in [("__aeabi_idivmod",True),("__aeabi_uidivmod",False)]:
    addr=syms[symbol]&~1
    uc.hook_add(UC_HOOK_CODE,division,signed,addr,addr)


def call(fn,*args):
    for reg,v in zip((UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3),args):
        uc.reg_write(reg,v & 0xffffffff)
    uc.reg_write(UC_ARM_REG_SP,stop)
    uc.reg_write(UC_ARM_REG_LR,stop|1)
    uc.emu_start(syms[fn]|1,stop,count=2000000)
    assert uc.reg_read(UC_ARM_REG_PC)==stop, fn
    return uc.reg_read(UC_ARM_REG_R0)


state = syms["clock_state"]


def accept(packet,slot=0):
    uc.mem_write(scratch,bytes(packet))
    return call("clock_set",state,scratch,len(packet),slot)


def snapshot():
    call("clock_snapshot",state,scratch)
    return bytes(uc.mem_read(scratch,13))


def screen(name):
    data=bytes(uc.mem_read(syms["frame"],2756))
    # Invert the panel's mounting rotation. Keep the original 1-bit pixels.
    im=Image.frombytes("1",(104,212),data).transpose(Image.Transpose.ROTATE_270)
    assert im.getbbox() == (0,0,212,104)
    assert 400 < im.histogram()[0] < 14000
    if name == "pair":
        tags = read_barcodes(im.convert("L"))
        expected = device
        if opts.wechat_qr:
            with Image.open(opts.wechat_qr) as src:
                raw_codes=read_barcodes(src.convert("RGB"))
            assert len(raw_codes)==1
            expected=raw_codes[0].bytes
        assert len(tags)==1 and tags[0].bytes==expected, "212x104 QR did not round-trip"
        print("Native 212x104 startup QR verified:", "WeChat" if opts.wechat_qr else "device label")
    im.resize((848,416),Image.Resampling.NEAREST).save(elf.parent/(name+".png"))


assert snapshot()[:7]==bytes.fromhex("e9070001000000")
binary=elf.with_suffix(".bin").read_bytes()
if "hm213_address" in syms:
    # The same compiled code must produce different GAP names and label
    # images on two boards, and the first name again after switching back.
    for address in [0x123456b38695, 0x12345612345f, 0x123456b38695]:
        device = ("HM213-%06X" % ((address >> 24) ^ (address & 0xffffff))).encode()
        uc.mem_write(scratch,address.to_bytes(6,"little"))
        call("hm213_set_name",scratch)
        assert bytes(uc.mem_read(syms["hm213_name"],13)) == device+b"\0"
        assert device in bytes(uc.mem_read(syms["device_info"],40))
        call("draw_start",syms["hm213_name"])
        screen("pair")
    assert device==b"HM213-A1B2C3"
else:
    device=re.search(rb"HM213-[0-9A-F]{6}\x00",binary)[0][:-1]
    assert bytes.fromhex(device[-6:].decode())[::-1]+bytes.fromhex("1342DE") in binary
    uc.mem_write(scratch,device+b"\0")
    call("draw_start",scratch)
    screen("pair")
ref=bytes([0x91,235,7,0,2,1,55,0,6,6,10,25])


def test_service():
    # SDK6 DA14585 attm_desc_128 is 20 bytes. Check the linked table itself,
    # including read, write-request and max-length bits used for discovery.
    table=syms["custs1_att_db"]
    for field,uuid,flags,length in [(0,0xff00,1,2),(2,0xff01,0x20009,13),
                                    (4,0xff02,1,2),(6,0xff03,0x20008,1)]:
        key,width,perm,maximum,_,data=struct.unpack("<IB3xIHHI",uc.mem_read(table+20*field,20))
        actual=struct.unpack("<H",uc.mem_read(data if field==0 else key,2))[0]
        assert (actual,width,perm,maximum)==(uuid,2,flags,length)

    # Substitute the SDK queue, 625 us register, ADC, timers and panel.
    # The actual connection, FF01 write, reschedule and publish paths run here.
    sent, timers, frames = {}, {}, []
    uc.mem_map(0x40000000,4096)
    def sample(cpu, kind, address, n, value, context):
        cpu.mem_write(address,bytes(4))
    uc.hook_add(UC_HOOK_MEM_READ,sample,None,0x400000fc,0x400000fc)

    def sdk(cpu,pc,size,fn):
        a,b,_,n=[cpu.reg_read(reg) for reg in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3)]
        out=0
        if fn=="read_supply":
            out=3075
        elif fn=="panel_temperature":
            out=17 + len(frames) % 11
        elif fn=="panel_ok":
            out=1
        elif fn=="panel_draw":
            assert a==syms["frame"]
            frames.append((bytes(cpu.mem_read(a,2756)), b))
            out=1
        elif fn=="app_easy_timer":
            out=max(timers,default=0)+1
            timers[out]=(a,b)
        elif fn=="app_easy_timer_cancel":
            del timers[a]
        elif fn=="ke_msg_alloc":
            assert a==0xfd03 and n in (19,8)
            out=scratch+128
        elif fn=="ke_msg_send":
            connection,index,length=struct.unpack("<BxHH",cpu.mem_read(a,6))
            assert connection==0
            sent[index]=bytes(cpu.mem_read(a+6,length))
        elif fn=="prf_get_task_from_id":
            out=a
        cpu.reg_write(UC_ARM_REG_R0,out)
        cpu.reg_write(UC_ARM_REG_PC,cpu.reg_read(UC_ARM_REG_LR))

    for fn in ("default_app_on_connection","read_supply","app_easy_timer","app_easy_timer_cancel",
               "ke_msg_alloc","ke_msg_send","prf_get_task_from_id",
               "panel_temperature","panel_ok","panel_draw","panel_busy"):
        loc=syms[fn]&~1
        uc.hook_add(UC_HOOK_CODE,sdk,fn,loc,loc)
    def write(v, handle=2, con=0):
        uc.mem_write(scratch,struct.pack("<BxHH",con,handle,len(v))+v)
        call("user_catch_rest_hndl",0xfd0a,scratch,0,0)
    write(ref)
    assert not timers and not sent
    call("user_app_connection",0,scratch)
    assert sent[2]==snapshot() and sent[4]==struct.pack("<H",3075)
    write(ref,con=1)
    write(ref,handle=6)
    assert not timers
    write(ref)
    assert sent[2]==ref[1:8]+bytes(6) and sorted(t[0] for t in timers.values())==[15,6000]
    write(ref[:-1])
    assert sent[2]==ref[1:8]+bytes(6)
    write(ref[:7]+bytes([59])+ref[8:])
    assert sorted(t[0] for t in timers.values())==[15,100]
    print("GATT service, connection, FF01 resynchronization and FF02 voltage passed")

    # Exercise the same scheduling and display routines used on the board.
    # Sensor values may drift, but they must not expand a minute update.
    start=bytearray(ref)
    start[5:8]=bytes([12,0,0])
    write(start)
    def paint():
        ident, = [k for k,(_,callback) in timers.items() if callback==syms["redraw"]]
        assert timers.pop(ident)[0]==15
        call("redraw")
        return frames[-1]
    old,full=paint()
    assert full
    for m in range(1,61):
        call("advance",m*60*1600)
        new,full=paint()
        assert snapshot()[4:6]==bytes([12+m//60,m%60])
        assert full==(m in (10,20,30,40,50,60)), m
        if not full:
            assert new != old, m
            for index,(a,b) in enumerate(zip(old,new)):
                if a==b: continue
                x=211-index//13
                for bit in range(8):
                    if (a^b) & (0x80>>bit):
                        y=(index%13)*8+bit
                        assert 21<=y<=82, (m,x,y)
                        assert 166<=x<=207, (m,x,y)
        old=new
    call("advance",62*60*1600)
    assert paint()[1], "a missed minute must resynchronize the display"
    # Synchronizing between boundaries must not restart a ten-minute countdown.
    start[5:8]=bytes([19,38,47])
    write(start)
    assert paint()[1]
    for seconds,minute,full in [(13,39,False),(73,40,True),(133,41,False)]:
        call("advance",seconds*1600)
        assert snapshot()[4:6]==bytes([19,minute])
        assert paint()[1]==full, minute
    print("12:00-13:00: 54 ones-only updates, full at :10, :20, :30, :40, :50 and :00")


test_service()
assert accept(ref)
assert snapshot() == ref[1:8]+bytes(6)
for index,wrong in [(0,0x94),(1,0),(3,12),(4,32),(4,0),(5,24),(6,60),(7,60),
                    (8,7),(9,0xc2),(10,0x8c),(11,31)]:
    v=bytearray(ref)
    v[index]=wrong
    assert not accept(v) and snapshot()==ref[1:8]+bytes(6)
for bad in (ref[:-1],ref+b"\0",ref[:9]+bytes(3),ref[:3]+bytes((1,29))+ref[5:]):
    assert not accept(bad)
def voltage_header(millivolts):
    call("draw_clock",state,millivolts,23)
    pixels=bytes(uc.mem_read(syms["frame"],2756))
    screen_img=Image.frombytes("1",(104,212),pixels).transpose(Image.Transpose.ROTATE_270)
    assert not screen_img.crop((158,0,206,2)).getbbox()
    assert not screen_img.crop((158,17,206,19)).getbbox()
    assert not screen_img.crop((207,6,210,13)).getbbox()
    return screen_img.crop((159,2,205,17)).tobytes()

assert voltage_header(3275)==voltage_header(3284)
assert voltage_header(3274)!=voltage_header(3275)
assert voltage_header(0)==voltage_header(3601)!=voltage_header(3600)
call("draw_clock",state,3280,23)
screen("clock")
call("draw_clock",state,3000,-128)
screen("voltage")
assert accept([0x91,235,7,3,12,19,38,0,1,7,2,6])
call("draw_clock",state,2850,21)
screen("term")
assert accept(ref)
# Midnight, month/year boundaries, lunar leap month, oscillator counter wrap,
# late callbacks and seconds remaining to next tick.
for y,m,d in [(2027,2,5),(2027,12,31),(2028,2,28),(2028,2,29),(2025,7,24),
              (2033,12,21),(2051,12,31)]:
    start=0x7ffff80
    v=bytes([0x91,y&255,y>>8,m-1,d,23,59,59,0,5,1,1])
    assert accept(v,start)
    assert call("clock_delay",state,start)==100
    assert not call("clock_update",state,1471)
    assert call("clock_delay",state,1471)==1
    assert call("clock_update",state,1472+48)
    next_day=date(y,m,d)+timedelta(days=1)
    if next_day.year==2052:
        assert snapshot()[:7]==bytes.fromhex("e9070001000000")
        continue
    assert snapshot()[:7]==struct.pack("<H5B",next_day.year,next_day.month-1,next_day.day,0,0,0)
    assert call("clock_delay",state,1472+48)==5997
    if next_day==date(2027,2,6):
        call("draw_clock",state,2995,-128)
        screen("spring")
    if next_day==date(2033,12,22):
        call("draw_clock",state,2800,-12)
        screen("leap")
    assert call("clock_update",state,1472+125*1600)
    assert snapshot()[4:11]==bytes([0,2,5,3,0,0,0])
print("ARM clock, invalid writes, rollover, drift and display tests passed")

if opts.wechat:
    lib=opts.wechat.resolve()/"miniprogram/lib/protocol.js"
    js = """
const p=require(process.argv[1]), rows=[]
for(let d=new Date(2025,0,1,12,34,56);d.getFullYear()<=2051;d.setDate(d.getDate()+1))
    rows.push([...p.packet(d,p.HMCLOCK)])
console.log(JSON.stringify(rows))
"""
    rows=json.loads(subprocess.check_output(["node","-e",js,str(lib)]))
    assert len(rows)==9861
    for i,v in enumerate(rows):
        assert accept(v), v
        raw=bytes(uc.mem_read(state,16))
        assert raw[6]==v[8] and raw[10:13]==bytes([1+(v[10]&127),v[11],v[10]>>7]), (i,v,raw)
        assert snapshot() == bytes(v[1:8])+bytes(6)
    print("WeChat -> ARM FF01: all 9861 daily packets match (2025-2051)")
