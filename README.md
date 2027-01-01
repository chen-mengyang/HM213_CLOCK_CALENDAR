# HM213 CLOCK CALENDAR · 盒马墨水屏时钟日历

> [!WARNING]
> **2.13 英寸 Flash 版尚未上板测试。** 已完成离线打包和仿真，尚未在实机上验证 Flash 写入、断电重启、手机微信扫码校时和分钟局刷。请勿将本版视为已验证的烧录版本。

用盒马 2.13 英寸拆机电子价签做一台桌面时钟日历。外壳只需打印主壳和后盖两件。屏幕后仰 12°，右侧留有 Type-C 口，背面可以开盖更换 18650 电池。

[打印与装配教程](docs/README.md) · [固件构建与微信校时](firmware/README.md) · [下载整套文件](https://github.com/chen-mengyang/HM213_CLOCK_CALENDAR/archive/refs/heads/main.zip) · [查看 FreeCAD 模型](enclosure/CAD/HM213_Press.FCStd)

![时钟日历外壳正面与 Type-C 侧孔效果图](docs/images/Preview.png)

**当前进度**　外壳已完成 CAD 装配检查，尚未实物试印。六触点样板在 RAM 试跑时已验证自动命名、电脑蓝牙校时和电压读取。仓库提供固件源码和[第二槽镜像打包工具](firmware/README.md#第二槽镜像)，不分发原厂固件、个人微信预览码或预编译镜像。

| 固件开机页 | 校时后 |
| --- | --- |
| ![开机设备标签和蓝牙名称](firmware/assets/pair.png) | ![24 小时时钟和农历](firmware/assets/clock.png) |

以上两张图由固件绘制，使用模拟时间和传感器数据。2.13 英寸 `HM213-六位编号` 和 4.2 英寸 `HM42-六位编号` 共用微信小程序。连接前可手动选择尺寸、输入设备名或编号，并核对要校时的设备。

- 图中是设备标签。在小程序内点「扫标签」，列表中完整蓝牙名称一致的设备会显示「标签匹配」。搜索框不会自动填入名称，其他设备仍会显示。
- 也可[构建微信扫一扫版](firmware/README.md#生成微信扫一扫版)。用微信扫描共用码打开小程序，默认显示「全部」，搜索框为空，不预选型号。使用旧预览版时，请扫描新预览码加载更新。

2.13 英寸默认尝试[分钟差分刷新](firmware/README.md#分钟刷新)。平时只更新变化的数字，整点和半点全刷。无法确认驱动格式的屏幕会回退到原厂全刷。

## 从哪里开始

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
