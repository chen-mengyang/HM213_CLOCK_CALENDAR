# HM213 CLOCK CALENDAR · 盒马墨水屏时钟日历

用盒马 2.13 英寸拆机电子价签做一台桌面时钟日历。外壳只需打印主壳和后盖两件。屏幕后仰 12°，右侧留有 Type-C 口，背面可以开盖更换 18650 电池。

[打印与装配教程](docs/README.md) · [下载整套文件](https://github.com/chen-mengyang/HM213_CLOCK_CALENDAR/archive/refs/heads/main.zip) · [查看 FreeCAD 模型](enclosure/CAD/HM213_Press.FCStd)

![时钟日历外壳正面与 Type-C 侧孔效果图](docs/images/Preview.png)

**当前进度**　外壳已完成 CAD 装配检查，尚未实物试印。图中的时钟和日期仅为显示效果示意，程序源码和可烧录固件尚未发布。

## 从哪里开始

| 目标 | 文件 |
| --- | --- |
| 第一次打印，先确认配合 | [试配盘](enclosure/Check/Try_A1.3mf)，包含正式后盖、主壳试框和充电板座小样 |
| 已有后盖，只打印主壳 | [标准主壳](enclosure/Print/Body_only.3mf) · [调整松紧](enclosure/README.md) |
| 一次打印主壳和后盖 | [双件盘](enclosure/Print/Press_A1.3mf) · [主壳 STL](enclosure/Print/01_Body.stl) · [后盖 STL](enclosure/Print/02_Lid.stl) |
| 对照实物核对尺寸 | [PDF 图解](docs/Guide.pdf)，第 3 页含 1∶1 轮廓和 40 mm 标尺 |

3MF 只含几何模型和摆放方向，需要在切片软件里选择打印机和耗材。充电板和弹簧片有不同规格，请先核对尺寸，通电前阅读[供电注意事项](docs/README.md#供电注意事项)。

## 仓库目录

| 目录 | 内容 |
| --- | --- |
| [enclosure/](enclosure/) | 机械外壳，含 FreeCAD 源文件、建模宏、STEP、STL、3MF 和试配件 |
| [firmware/](firmware/) | 时钟日历程序目录，预留给后续源码和构建说明 |
| [docs/](docs/) | 物料清单、试配方法、装配步骤、换电池说明和图片 |

## 许可证

本项目的外壳设计、FreeCAD 建模宏、原创图片和教程采用 [MIT 许可证](LICENSE)。外部链接指向的资料遵循各自的许可条款。
