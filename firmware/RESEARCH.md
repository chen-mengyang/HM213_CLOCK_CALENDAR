# 2.13 英寸盒马价签时钟项目对照

检索范围包括 HMCLOCK、HM_CLOCK、DLG-CLOCK、盒马价签、HINK-E0213A41、DA14585、BLE 校时和原版的公开分支。下面列出与板型、通信、构建或界面直接相关的项目。结论针对可核对的代码版本。不同商家使用的固件可能有改动。

| 项目 | 核对内容 | 与 HM213 的关系 |
| --- | --- | --- |
| [tpunix/HMCLOCK 中文原版](https://github.com/tpunix/HMCLOCK/tree/0d1a576da2365b7fc1efa0d9e4174b784282152a) | [支持的屏幕](https://github.com/tpunix/HMCLOCK/blob/0d1a576da2365b7fc1efa0d9e4174b784282152a/Readme.MD)、[板型初始化](https://github.com/tpunix/HMCLOCK/blob/0d1a576da2365b7fc1efa0d9e4174b784282152a/src/user_peripheral.c#L194-L199)、[手机端](https://github.com/tpunix/HMCLOCK/blob/0d1a576da2365b7fc1efa0d9e4174b784282152a/weble/webApp.html)、[时钟记录](https://github.com/tpunix/HMCLOCK/blob/0d1a576da2365b7fc1efa0d9e4174b784282152a/src/user_custs1_impl.c) | A41/A55 黑白 212 × 104，五点和六点两种接线。沿用设备编号算法、校时特征属性和数据格式，广播名前缀改为 `HM213-`。没有移植自写 Flash、升级和晶振校准功能。 |
| [terenceang/HMCLOCK-EN](https://github.com/terenceang/HMCLOCK-EN) | [A41 排线和主板资料](https://github.com/terenceang/HMCLOCK-EN/blob/main/Hardware/HINK-E0213A41-FPC.md) | 对照排线和接线。只看屏幕型号不能确认主控、供电和固件。英文分支声明的 MIT 范围有限。 |
| [zhuannn/HMCLOCK](https://github.com/zhuannn/HMCLOCK) | [月历绘制](https://github.com/zhuannn/HMCLOCK/blob/master/src/user_custs1_impl.c#L957-L1070)、[切换方式](https://github.com/zhuannn/HMCLOCK/blob/master/weble/webApp.html#L309-L333)、[按键与广播](https://github.com/zhuannn/HMCLOCK/blob/master/src/user_peripheral.c#L490-L529) | 有钟面和整月日历两页。其特征记录长度、切换命令和唤醒方式有差异。小程序不向未知设备发模式切换指令。 |
| [kxn/HMCLOCK](https://github.com/kxn/HMCLOCK/blob/master/BUILD.md) | GNU Arm 工具链与 SDK 6.0.22.1401 | 可用来比较构建流程。本工程从 SDK 工程解析源文件列表，在输出目录生成配置。 |
| [seriaTvT/DA14585-ESL-213](https://github.com/seriaTvT/DA14585-ESL-213) | A41、可定制表盘和 Web BLE | 可对照板型。通信协议独立，不能按 HMCLOCK 校时。 |
| [solar2ain/ink-tag-da14585](https://github.com/solar2ain/ink-tag-da14585) | [支持设备](https://github.com/solar2ain/ink-tag/blob/main/docs/en/devices.md)，多型号日历和图片管理 | 另有配套管理端。不能仅凭 DA14585 判断 BLE 协议兼容。 |
| [snowboys/DLG-CLOCK-Calendar](https://github.com/snowboys/DLG-CLOCK-Calendar) | 彩色价签、离线日历和校准 | 与本次单色表盘分开考虑。 |
| [5Breeze/HMCLOCK_ESP32SERVER](https://github.com/5Breeze/HMCLOCK_ESP32SERVER) | 由 ESP32 作为授时端 | 本项目直接由微信发送本地时间，无需另装 Wi-Fi 主机。 |

## 设备编号

[原版 HMCLOCK 的编号算法](https://github.com/tpunix/HMCLOCK/blob/0d1a576da2365b7fc1efa0d9e4174b784282152a/src/user_peripheral.c#L124-L152)将 OTP 中的蓝牙地址分成两组，每组三字节，逐对异或。HM213 的[自动编号实现](src/identity.c)沿用这一计算方式。按 SDK 的小端存储顺序，六字节地址 `b[0]…b[5]` 对应的三个结果依次为 `b[2] ^ b[5]`、`b[1] ^ b[4]`、`b[0] ^ b[3]`。每个结果转成两位大写十六进制，保留前导零。固件先生成名称，再设置静态随机地址的最高两位。型号只出现在前缀 `HM213-` 中。

若 OTP 中的 `BD_ADDR` 六字节全为 `00` 或全为 `FF`，固件调用 [Renesas SDK 6.0.22.1401](https://www.renesas.com/en/document/swo/sdk60221401-da1453x-da145856) 的 `default_app_generate_unique_static_random_addr`，用生产时间戳和测试站信息生成稳定地址，再按相同规则计算编号。可在 SDK 的 `sdk/app_modules/src/app_default_hnd/app_default_handlers.c` 中核对。此过程只读主控 OTP。

默认 `--id auto` 允许相同板型共用一个 BIN。六位编号只有 24 位，不同地址可能得到相同结果。若需固定编号，按[构建说明](README.md#设备编号)分别指定 `--id`，每台使用不同的值。开机设备标签由[显示代码](src/display.c)按本机名称动态生成。微信扫一扫版共用小程序入口码，设备名称仍以开机页文字为准。

[仿真测试](tests/test_clock.py)在同一份自动编号固件中依次模拟两块板，再切回第一块。示例地址 `0x123456B38695` 的两半异或得到 `A1B2C3`，`0x12345612345F` 得到 `000009`。切回第一块时应再次显示 `HM213-A1B2C3`。这些示例只用于验证编号和开机画面，实机编号需从板上读取。

## 实现取舍

- 固件和小程序可以独立构建。HM42 的日历、相册与回执机制继续保留在 4.2 英寸设备中。2.13 英寸选用大字时钟，日期、农历、节气和节日同屏显示。
- 与 HM42 的构建方式一样，使用 DA14585、SDK 6.0.22.1401 和 GNU Arm。显示驱动按 [IL3897](https://cursedhardware.github.io/epd-driver-ic/IL3897.pdf) 和 [SSD1675B](https://cursedhardware.github.io/epd-driver-ic/SSD1675B.pdf) 的命令表和第 6.5–6.7 节设计。全刷使用屏幕预置波形。差分刷新保持完整扫描周期，在 `0x26` 和 `0x24` 分别写入旧帧和新帧。两帧同色时不驱动，异色时按转换方向施加相反极性，单相持续 10 帧。只临时改写 `0x32` 的波形表，驱动电压与行时序仍由屏幕提供。实际温度适应性、残影和对比度需实测。
- [不同 A41 批次的实测记录](https://github.com/seriaTvT/DA14585-ESL-213#the-waveform-and-the-luts-shape)提到 7 组与 10 组两种布局，不能由触点数推断。[HMCLOCK 的读回实验](https://github.com/tpunix/HMCLOCK/blob/0d1a576da2365b7fc1efa0d9e4174b784282152a/src/epd/epd.c#L272-L298)使用 `0x33`，两份手册未将其列为通用型号识别命令。本项目在首次尝试局刷时使用两组不同的标记、分别上拉和下拉读回，再从 OTP 重新加载出厂设置。只有长度和内容均通过校验时才启用对应的差分波形。
- 这里的闰月和节气按[香港天文台公农历对照表](https://www.hko.gov.hk/tc/gts/time/conversion.htm)的民用日期处理。程序根据收到的年月日计算星期和农历，不依赖每日联网。
- 原版 HMCLOCK 的上述版本未见整仓许可声明。此仓库只提供自己编写的实现、生成工具、日历数据、带独立授权的点阵字形和测试。没有打包原项目源码、固件、原始字库或厂商 SDK。

## 六触点板的波形表识别

一块出厂记录为 `09 FF` 的样板在执行 `0xB1` 前，连续两次通过 `0x33` 读回了各自的 70 字节标记，后面紧跟 `19 41 A8 32 30 0A` 和 25 个 `21`。旧代码要求标记后全为零或全为 `FF`，因此将这块板判为未知，后续刷新一直使用全刷。

六触点版现在额外识别这一种完整回读。弱下拉和弱上拉两次结果必须匹配同一类型，任何一项不符仍回退全刷。上述字节只用于比较。程序不会把它们当作驱动电压写回。

独立探测程序已在样板上识别出 7 组。部分样板的显存回读完全一致，屏面仍停留在原价签画面。更换板屏后，另一块六触点样板识别出 7 组并通过实屏验证。请以屏面实际变化判断刷新结果。

六触点版在刷新期间保持主控唤醒，等屏幕退出忙状态后恢复休眠设置。整屏刷新采用实测过的 `0xF7` 流程，局刷采用 `0xC7` 保留临时差分波形。样板连续两次跨分钟只更新了分钟个位，整点全屏刷新，写入第二槽后能独立上电启动。

[返回固件使用说明](README.md)
