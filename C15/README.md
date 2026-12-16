# RV1126B IP KVM · C15

**建议首批只做裸板，来板先试插，电源区首焊 13 件。整板贴装及 USB 3.x、DP Alt Mode 功能验收暂缓。** 2026-12-16，基于 C14 归档另建，未下单。参考面按原口径 31 → 0，局部阻抗偏差 201 → 141，其中 69 处仍超 ±20%。35 组已补算，原生完整性检查仍未全部通过。解压后用浏览器打开 [index.html](index.html) 即可离线查看核验位置。

|用途|入口|
|---|---|
|唯一裸板制造包|[C15-Gerber.zip](Prototype/C15-Gerber.zip) · [规格及审稿要点](Prototype/Order.md)|
|首焊|[13 件清单](Prototype/Power-first.csv) · [上电步骤](Prototype/PowerChecks.md) · [阶段表](Prototype/Stages.csv)|
|机械|[交互式 3D](3D/3D.html) · [原图、尺寸差异和试装方法](3D/Mechanical-C15.md) · [接口位置](Assembly/Panel.csv)|
|电气复核|[完整结论](Review/Signoff.md) · [USB 走线](Review/USB.html) · [接口与跳帽](Review/Interfaces.md) · [铜箔压降](Review/DC.md)|
|源文件|[嘉立创 EDA 专业版工程](EDA/KVM.eprj3) · [PCB](EDA/pcb/KVM.epcb2) · [原理图](EDA/sch/KVM/KVM.esch2)|
|后续装配|[顶面](Assembly/Top.png) · [底面](Assembly/Bottom.png) · [分阶段物料](Assembly/Parts.csv) · [针脚坐标](Assembly/Pinmap.csv) · [核心板双座](Assembly/J1-sockets.csv)|
|TF 导出为引导盘|[Linux 配置与验证](Linux/README.md) · [SDMMC0 电源域](Linux/SDMMC0.md)|

[交互反射图](Review/Comparison.html) · [C14 与 C15 的 201 处偏差对照](Review/Comparison/SliceComparison.md) · [参考面复核](Review/Comparison/ReferenceGaps.md) · [35 组核对](Review/Coverage35.csv) · [插向与边沿](Review/USB/UsbReflection.md)

保留前沿 BOOT、RESET、TF，后沿 USB 3 Type-B、卧式 24P Type-C、12 V DC 和千兆 RJ45。底板为六层单板，无 PoE。J2 接原有外置 RK628D，使用 30P 0.5 mm 排线，先按 [1 对 1 导通表](Assembly/FPC-30.csv) 实测两端。随附 30 转 24 线不能按直通线接。

请保留整个 EDA 文件夹结构，在副本上编辑。工程变动或重新铺铜后应重新核验。原生导出的顶层锡膏存在重复窗口，不能直接覆盖制造包。根目录 SHA256SUMS 校验所有交付文件。Review 内的原始输出保留自动检查未通过的原因，未把补充计算写回为原生通过。
