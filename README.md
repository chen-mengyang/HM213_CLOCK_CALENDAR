# HM213 CLOCK CALENDAR · 盒马墨水屏时钟日历

> [!IMPORTANT]
> **2.13 英寸六触点黑白屏（212 × 104）实测通过。** 每逢整 10 分钟全刷，其余分钟只刷新个位。已验证 Flash 写入和回读、断电重启、微信扫码进入小程序和蓝牙校时。微信预览码会过期，失效后可直接打开小程序搜索设备。

用盒马 2.13 英寸拆机电子价签做一台桌面时钟日历。外壳只需打印主壳和后盖两件。屏幕后仰 12°，右侧留有 Type-C 口，背面可以开盖更换 18650 电池。

[打印与装配教程](docs/README.md) · [固件构建与微信校时](firmware/README.md) · [下载整套文件](https://github.com/chen-mengyang/HM213_CLOCK_CALENDAR/archive/refs/heads/main.zip) · [查看 FreeCAD 模型](enclosure/CAD/HM213_Press.FCStd)

![时钟日历外壳正面与 Type-C 侧孔效果图](docs/images/Preview.png)

**每次重新上电都要校时。** Flash 保留程序，断电后时钟需要重新获取时间。换电池后也请按以下步骤操作。

1. 开启手机蓝牙，用微信「扫一扫」打开[墨水屏校时小程序](https://github.com/chen-mengyang/hm_epaper_wechat)。如果开机页的预览码已过期，扫电脑上[重新生成的预览码](firmware/README.md#生成微信扫一扫版)即可，无需重刷固件。已经能打开小程序时可直接进入。
2. 点「搜索附近设备」，核对开机页上的完整名称 `HM213-六位编号`，再点「连接」。
3. 点「同步时间」，等屏幕切换到时钟，核对日期和时间与手机一致。校时后可以断开蓝牙。

| 固件开机页 | 校时后 |
| --- | --- |
| ![开机设备标签和蓝牙名称](firmware/assets/pair.png) | ![24 小时时钟和农历](firmware/assets/clock.png) |

以上为固件绘制的示例图，使用模拟时间和传感器数据。2.13 英寸 `HM213-六位编号` 和 4.2 英寸 `HM42-六位编号` 共用微信小程序。连接前可手动选择尺寸、输入设备名或编号。

- **默认构建**显示图中的设备标签。先打开小程序，再点「扫标签」，列表中完整蓝牙名称一致的设备会显示「标签匹配」。搜索框不会自动填入名称，其他设备仍会显示。
- **[微信扫一扫版](firmware/README.md#生成微信扫一扫版)** 在开机页显示打开小程序的共用码。首次进入默认显示「全部」，搜索框为空，不预选型号。

2.13 英寸默认尝试[分钟差分刷新](firmware/README.md#分钟刷新)。每逢分钟十位变化时全屏刷新，减少残影。其余分钟只更新个位。无法确认驱动格式的屏幕会回退到原厂全刷。

## 从哪里开始

外壳已完成 CAD 装配检查，尚未实物试印。仓库提供固件源码和[第二槽镜像打包工具](firmware/README.md#第二槽镜像)，不分发原厂固件、个人微信预览码或预编译镜像。其他硬件批次请先核对分区并在 RAM 试跑。

| 目标 | 文件 |
| --- | --- |
| 第一次打印，先确认配合 | [试配盘](enclosure/Check/Try_A1.3mf)，包含正式后盖、主壳试框和充电板座小样 |
| 已有后盖，只打印主壳 | [标准主壳](enclosure/Print/Body_only.3mf) · [调整松紧](enclosure/README.md) |
| 一次打印主壳和后盖 | [双件盘](enclosure/Print/Press_A1.3mf) · [主壳 STL](enclosure/Print/01_Body.stl) · [后盖 STL](enclosure/Print/02_Lid.stl) |
| 对照实物核对尺寸 | [PDF 图解](docs/Guide.pdf)，第 3 页含 1∶1 轮廓和 40 mm 标尺 |
| 构建 2.13 英寸时钟，选择微信校时目标 | [固件和测试步骤](firmware/README.md) · [支持的屏幕与协议](firmware/RESEARCH.md) |

3MF 只含几何模型和摆放方向，需要在切片软件里选择打印机和耗材。充电板和弹簧片有不同规格，请先核对尺寸，通电前阅读[供电注意事项](docs/README.md#供电注意事项)。

## 仓库目录

| 目录 | 内容 |
| --- | --- |
| [enclosure/](enclosure/) | 机械外壳，含 FreeCAD 源文件、建模宏、STEP、STL、3MF 和试配件 |
| [firmware/](firmware/) | DA14585 时钟固件、显示驱动、构建脚本、协议调研和仿真测试 |
| [docs/](docs/) | 物料清单、试配方法、装配步骤、换电池说明和图片 |

## 许可证

本项目的外壳设计、FreeCAD 建模宏、原创固件代码、原创图片和教程采用 [MIT 许可证](LICENSE)。固件使用的字体子集按 [SIL OFL 1.1](firmware/assets/OFL.txt) 分发。外部资料和 SDK 遵循各自的许可条款。
