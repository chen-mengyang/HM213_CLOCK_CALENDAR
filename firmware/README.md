# HM213 固件 · 2.13 英寸桌面时钟

面向 DA14585 和 HINK-E0213A41-FPC 黑白 212 × 104 价签。与 4.2 英寸 HM42 共用一个微信校时小程序。小屏显示 24 小时时钟、公历、星期和农历。节日或节气当天显示名称，平日显示距下个节气的天数，春节前 99 天内优先倒数春节。

| 上电等待校时 | 正常走时 |
| --- | --- |
| ![开机设备名和二维码](assets/pair.png) | ![冬月廿五，距春节 35 天](assets/clock.png) |
| ![距谷雨八天](assets/term.png) | ![正月初一，温度不可用时显示供电电压](assets/spring.png) |

以上是 ARM 固件绘制的像素放大图，使用模拟输入。**当前为 RAM 试验版**，不含可直接写入 Flash 的镜像。六触点 A41 样板已通过电脑蓝牙校时和跨分钟走时测试。测试时，开机和两帧时钟的 2,756 字节显存分别读回一致，但样板屏幕中部仍保留旧价签。完整显示、长时间走时、手机微信实扫和五触点实机仍需验证。

## 同一个微信小程序怎么用

1. 根据开机页文字选择入口。显示「微信扫一扫」时，用微信扫一扫打开小程序。带设备参数的码会预填完整名称，点「搜索附近设备」。显示「微信小程序 / 扫标签校时」时，先打开「墨水屏校时」，再点小程序内的「扫标签」读取蓝牙名称。
2. 也可手动选「2.13 英寸」再点「搜索附近设备」。默认名称是 `DLG-CLOCK-213A41`。核对名称后点「连接」，再点「同步时间」。看到「时间已发送」后检查屏幕。搜索、扫码、连接都不会自动校时。
3. 要给另一块屏同步，点「切换设备」，选「4.2 英寸」，连接 `HM42-…` 后点「仅校时」或「同步日历和时间」。照片、日程只发给支持该功能的 4.2 英寸设备。
4. 校时后可以断开手机。新固件启动时约每 400 ms 广播一次，已校时且断开后约每 1.5 秒广播一次。没有外接按键也能再次搜索。免配对，请在可信环境中使用。原版 HMCLOCK 和商家固件的广播时机可能不同。

上栏电池图标表示主控供电端电压分档。经过稳压后，不能由此推算 18650 剩余容量。中下栏优先显示上次屏幕控制器的温度读数，不能当作校准过的室温。温度不可用时显示供电电压，均不可用时显示横杠。

## 认板和供电

默认选择排线标注 `HINK-E0213A41-FPC`、主板长边有一排六个金色测试点的版本。另两个独立焊盘不计入这一排。排线无法确认芯片型号。**核实主控和 PCB 走线后再加载**。两种接线独立编译，不在运行中轮流试引脚。

| PCB | EN | BUSY | RST | D/C | CS | CLK | SDI |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 六点，默认 | P2_3 | P2_0 | P0_7 | P0_5 | P2_1 | P0_0 | P0_6 |
| 五点 | P2_3 | P1_1 | P1_0 | P0_7 | P2_1 | P0_1 | P2_0 |

上表是 MCU 至显示屏的信号，不能用作下载触点顺序。使用外部 32.768 kHz 晶振。Flash 片选 P0_3 保持高电平。原生显存每行 13 字节，共 2,756 字节，白色为 1。天线在右侧时横屏坐标映射为 `(y, 211-x)`。

> [TP4056 充电电压为 4.2 V](https://www.toppwr.com/product/view.php?id=478)，[DA14585 的 VBAT3V 绝对最大值为 3.6 V](https://www.renesas.com/en/document/dst/da14585-datasheet#page=24)。请先核对主板的稳压和保护电路，未确认前不要把电芯或充电模块输出直接接到价签。参见[供电注意事项](../docs/README.md#供电注意事项)。

## 构建和试运行

在本目录运行命令。使用 Python 3.10+、[Renesas SDK 6.0.22.1401](https://www.renesas.com/en/document/swo/sdk60221401-da1453x-da145856) 和 GNU Arm Embedded Toolchain 10-2021.10。使用 SDK 自带的 DA14585 示例、库和头文件，无需安装 Keil。将工具链的 bin 目录加到 PATH 或设置 `ARM_GCC_BIN`。若本机已有同一用户目录下的 `e2_studio/workspace/HM42_calendar/DA145xx_SDK/6.0.22.1401`，可省略 `--sdk`。

```powershell
python -m pip install -r requirements.txt
python build.py --sdk C:/Renesas/DA145xx_SDK/6.0.22.1401 --pads 6 --id 213A41
```

默认设备标签版只需要 Python 依赖中的 qrcode。也可设置环境变量 `DA145XX_ROOT` 指向包含 sdk 和 projects 两个子目录的版本根目录。构建目录为 `out/p6-213A41/`，生成 `hm213.elf`、`hm213.map` 和 `hm213.bin`。不会连接硬件或修改 SDK。

- 每台新时钟请使用不同的六位十六进制 `--id`。设备名称、二维码和 BLE 静态随机地址会同时改变。相同编号的镜像会使用相同蓝牙地址。
- 五点板用 `--pads 5`。默认在每分钟变化时用面板预置波形刷新覆盖变化区域的扫描带，最窄 160 行，连续八次后全刷。缩小扫描带只是实验功能，可能仍会闪烁。加 `--full-only` 生成独立的全刷对照版。
- 确认供电、下载接口和主控后，由支持 DA14585 的调试器加载 ELF 到 SRAM。裸 BIN 的加载地址是 `0x07FC0000`，前两个小端 32 位字为初始 MSP 和复位入口。只在 RAM 中测试。本工程没有开机自刷或 OTP 写入流程。不要把裸 BIN 当作带引导头的 SPI Flash 镜像。
- 首次上板依次检查开机码、屏幕朝向、首次校时、跨分钟刷新、断开重连、零点切换和静态电流。若显示异常先停用局部刷新。RAM 试跑断电即失效，墨水屏可能保留最后一帧。重新加载后要再次校时。

## 生成微信扫一扫版

准备 [hm_epaper_wechat](https://github.com/chen-mengyang/hm_epaper_wechat) 小程序项目，在本地配置有预览权限的 AppID。登录微信开发者工具并启用服务端口。下面以 PowerShell 7 为例，在本固件目录执行。把第一行改为实际路径。第一条脚本会按[微信开发者工具预览流程](https://developers.weixin.qq.com/miniprogram/dev/devtools/cli.html)生成开发预览码，不提交审核。

```powershell
$app = 'C:/work/hm_epaper_wechat'
$id = '213A41'
$name = "DLG-CLOCK-$id"
& "$app/preview.ps1" -Device $name
$qr = "$app/.cache/$name/preview.png"
python build.py --id $id --wechat-qr $qr
python tests/test_clock.py --elf "out/p6-$id-wechat/hm213.elf" --wechat-qr $qr --wechat $app
```

固件输出在 `out/p6-213A41-wechat/`，测试会生成实际开机预览 `pair.png`，并从 212 × 104 的单色像素解码回原始内容。微信扫码携带 `pages/home/home?device=DLG-CLOCK-213A41`，设备编号应与构建参数对应。原有无参数入口仍可手动选 4.2 英寸。扫码不会抢占进行中的连接或传输。

开发预览码有时效和账号限制。过期后可在电脑上生成新码，直接用手机扫电脑上的码，再连接已运行的设备。要更新设备开机页则需要重新构建和加载。临时码、带码程序和开机预览仅留在本机。没有指定 `--wechat-qr` 时仍生成无时效的设备名称标签。

已发布的小程序可提供[官方方形二维码](https://developers.weixin.qq.com/miniprogram/dev/server/API/qrcode-link/qr-code/api_createqrcode.html)。该构建选项不接受圆形小程序码。二维码采用整数倍像素显示，四周至少留四个模块的白边。若内容太长，程序会拒绝生成难以识别的单像素码。

## 蓝牙接口

设备名为 `DLG-CLOCK-xxxxxx`，服务 UUID 为 `FF00`。小程序会检查设备名、特征属性和记录长度，随后按型号发包。

| 特征 | 权限和用途 |
| --- | --- |
| FF01 | 读取 13 字节时钟记录。有响应写入 12 字节本地时间。 |
| FF02 | 读取 2 字节小端毫伏值，0 表示无读数。4.2 英寸 HM42 在这里提供回执，不能混用。 |
| FF03 | 保留原版识别所需的写属性。此实现不执行控制命令，小程序不写。 |

时间包依次为 `0x91`、公历年低字节、高字节、月减一、日、时、分、秒、星期（日为 0）、农历年减 2020、农历月减一（闰月置最高位）、农历日。固件检查范围，按公历重新计算星期、农历和节气。只支持 2025 至 2051 年。

FF01 读取依次为公历年低字节、高字节、月减一、日、时、分、秒、已校时分钟数（4 字节）、校准值（2 字节，当前为零）。上电未校时时提供 2025 年 1 月 1 日的初始记录以供识别，屏幕只显示等待校时页。按 BLE 时基对齐下一分钟，刷新任务不参与累计计时。记录在连接、校时和分钟更新时写入，不作为显示完成回执。

## 测试和资料

```powershell
python tests/test_clock.py
python tests/test_label.py
python tests/test_panel.py
# 可选，需要 Node.js 和另一个仓库的本地源码
python tests/test_clock.py --wechat C:/work/hm_epaper_wechat
```

时钟测试默认读取六点版 `out/p6-213A41/hm213.elf`。其他版本可传 `--elf` 指定路径。Unicorn 运行 ELF 中的 ARM 代码，模拟 ROM 函数、BLE 消息、定时器和 GPIO。测试覆盖特征权限、上电识别、重复校时、错误包、跨年、闰月、计时回绕、二维码解码、SPI 发送和 BUSY 超时。可选联测把小程序生成的 9,861 个逐日时间包送入固件解析函数。测试输出图片保存在 ELF 所在目录。

- [相关项目和协议调研](RESEARCH.md) · [打印与装配](../docs/README.md) · [项目首页](../README.md)
- 原创代码和教程采用 [MIT](../LICENSE)。SDK 需独立获取并遵守其许可。点阵字形来自 [Noto Sans SC](https://github.com/google/fonts/tree/d50d12f162efc7bde4ce60f64b03949c56c9f317/ofl/notosanssc)，保留 [SIL OFL 1.1](assets/OFL.txt)。用 `python tools/glyphs.py 字体文件路径` 可重建。
- [日历表生成工具](tools/calendar_data.py)读取[香港天文台](https://www.hko.gov.hk/en/gts/time/calendar/text/files/T2027e.txt)的 T2024e.txt 至 T2052e.txt，运行 `python tools/calendar_data.py 表格目录` 可重建。正常编译不需要下载字体或日历表。
