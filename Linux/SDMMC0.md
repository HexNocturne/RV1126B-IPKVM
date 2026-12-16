# C17 TF 接口与 UHS-I 启用条件

**建议先用 3.3 V High Speed 验证整卡读写与启动，再试 SDR50。** 正点原子 ATK-CLRV1126B 的引脚资料确认 B32–B37 具有 1.8/3.3 V 双电压标注。未找到该批核心板的电源原理图、出厂电阻配置、对应 Linux DTS、实测协商日志或电压波形。单凭引脚表不能确认自动切换，也无法承诺五档都能用。

## 原始依据

- 用户提供的《RV1126B核心板引脚定义表格V1.1.xlsx》和《RV1126B核心板引脚复用表格V1.1.xlsx》两表交叉核对。A 座第 45–50 行为 SDMMC1，电源域均为 3.3 V。B 座第 31–38 行包含 SD 电源控制、检测和六根 SDMMC0 信号。B32–B37 默认 Func1。A 座第 70 行 A112 为 VCCIO_SD_OUT，总线电平检测，未作为电源输出。板上 A112 悬空。
- Rockchip RV1126B Datasheet V1.4 第 1 章 SD/MMC Interface 列 SD3.0 兼容和 1/4 位总线，表中未逐一保证这块核心板的频率和 DDR50。可参照[瑞芯微公开手册](https://opensource.rock-chips.com/images/8/82/Rockchip_RV1126B_Datasheet_V1.4-20250930_%28public%29.pdf)。
- 速率源自 [SD Association 总线表](https://www.sdcard.org/cms/wp-content/uploads/2023/06/SDA_computex2023_Overview.pdf#page=13)。[瑞芯微《RV1126B 硬件设计指南 V1.0》](https://github.com/gsimon75/DeciHD_rockchip_docs/blob/main/rv1126b/RV1126B_Hardware_Design_Guide_V1.0_20250828_CN.pdf)第 69～71 页明确该芯片 SDR104 最高 200 MHz，VCCIO2 需可切换供电。核心板实现仍待核实。

| 模式 | 信号电平 | 规范时钟 | 四位理论上限 | C17 判定与验证重点 |
|---|---|---|---|---|
| High Speed | 3.3 V | 50 MHz | 25 MB/s | 初始调试，先做满盘读写与断电重枚举 |
| SDR12 | 1.8 V | 25 MHz | 12.5 MB/s | 待核实控制器、卡和电平切换，适合检验 CMD11 |
| SDR25 | 1.8 V | 50 MHz | 25 MB/s | 待核实，同频检查 1.8 V 裕量 |
| SDR50 | 1.8 V | 100 MHz | 50 MB/s | 首选提速目标，先确认采样相位及调谐 |
| DDR50 | 1.8 V | 50 MHz 双沿 | 50 MB/s | 独立核对主控与驱动 DDR 能力，不能由 SDR50 推断 |
| SDR104 | 1.8 V | 208 MHz | 104 MB/s | 按芯片资料最多 200 MHz、100 MB/s，须调谐和实测 |

## 接线与供电

| B 座 | SoC 引脚 | 网络 | 终点 |
|---|---|---|---|
| 30 | GPIO0_B0 | SD_EN | U3.3 高有效，R16 下拉 |
| 31 | GPIO0_A5 | SD_CD | J8.9，启用上拉，实测插卡极性 |
| 32 | GPIO2_A1 | SD1 | J8.8 |
| 33 | GPIO2_A0 | SD0 | J8.7 |
| 34 | GPIO2_A4 | SDCK / SDCLK | R17 22 Ω → J8.5 |
| 35 | GPIO2_A5 | SDCMD | J8.3 |
| 36 | GPIO2_A3 | SD3 | J8.2 |
| 37 | GPIO2_A2 | SD2 | J8.1 |

参考指南图 2-54 的 P 沟道开关低有效。底板改用高有效 AP2112，R16 下拉默认断开卡电源。应从 eMMC 先启动，再由 GPIO0_B0 高电平开启 U3。不能假定芯片 ROM 阶段就能从 J8 引导。按该指南第 32 页，在上电前确认 B31 插卡接地、空座为高。高电平时 GPIO2 域可能复用为 JTAG，需验证热插拔及首次识卡。

J8.4 的卡供电 VDD 保持 3.3 V。U3 的使能允许整卡掉电恢复。CMD11 后由核心板侧调节 I/O 电源 VQMMC，切换期间卡供电保持不变。不得将 J8.4 或 A112 直接接 1.8 V。检查上电和关断时序及残压。R11–R15 已移除，CMD 与 DAT[3:0] 在引导程序和内核中须启用随 I/O 域变化的上拉，并核实等效阻值和上升时间。若内部上拉不足，需要引出经确认的可切换电源并重做上拉设计。参考指南表 2-31 建议 CLK、CMD、DAT 各串 22 Ω，DET 串 100 Ω。底板仅在时钟串 R17。核实核心板实际串阻、信号边沿及专用低电容 ESD 防护。连续写卡前先确认 U3 温升，掉电和插拔时检查放电。

## BSP 合并和验收

1. 查找厂方 SDMMC0 节点、GPIO2_A0–A5 引脚组、IO domain，以及核心板上实际给 VCCIO_SD 供电的可调稳压器。核对其工作范围、其他负载和是否需要改电阻。没有证据前保留 no-1-8-v 和 50 MHz 上限。JTAG 和 UART 不能占用这组引脚。
2. 将外部固定 3.3 V 卡电源建模为由 GPIO0_B0 控制的 vmmc。模板按 GPIO0_B0 在 bank 0 的偏移 8 给出 `regulator-fixed` 和 `enable-active-high`，[绑定说明](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/devicetree/bindings/regulator/fixed-regulator.yaml)可供核对。先匹配 BSP 标签、引脚复用、供电和延时。按 BSP 配置原生 DETN 与上拉，避免重复配置 cd-gpios。使用[分档配置模板](sdmmc0.example.dtsi)结合[内核 MMC 绑定](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/devicetree/bindings/mmc/mmc-controller-common.yaml)。模板含待替换标签，不是可刷写镜像。不能把 U3 当作 vqmmc。
3. 用测试卡从 eMMC 启动。确认引导程序不会把带 Ventoy 的 J8 误选为本机系统盘。用示波器记录 J8.4、CLK、CMD、DAT 及经核实的检测点。验证初始 3.3 V、CMD11、1.8 V 稳定和失败后的完整断电恢复。SDR104 需验证 CMD19 调谐，保留各温度点相位窗口。
4. 部署后在核心板执行 `./mmc-status.sh /dev/mmcblkN`，先核对实际卡号。保存内核 debugfs 的 timing spec、signal voltage、bus width、clock 与 actual clock。工具只读，缺少 debugfs 会明确报错。节点标志、标卡速度和 USB 的 super-speed 均无法证明实际卡模式。
5. 先做卡端大文件读写、同步、哈希校验、重启和错误计数。卸载所有分区后才导出整盘。再在 USB-B、USB-C 正反插和视频并发时分开测试，记录主机持续读写 MB/s，观察 CRC、重调谐和超时。写卡后安全弹出再切换。任何档位不稳定时退回前一档。

## 电压切换的证据

《ATK-CLRV1126B 核心板使用参考手册 V1.0》第 3.1 节描述底板 5 V 输入及其他外设供电。《ATK-CLRV1126B 核心板规格书 V1.0》列出 SDMMC 驱动。在板载芯片资料的《Rockchip RK801 Datasheet V1.1》第 15 页，LDO1 和 LDO2 标有 0.5–3.4 V 可编程输出。现有图纸没有把这两路中的任一路明确连到 SD I/O 域。板载 1.8 V 固定稳压器或 RK801 的可编程能力都不能证明 SDMMC0 的切换电路存在。B30 控制卡上电，不控制 SD I/O 电压。A112 在表中标为开发板未使用，本版悬空。

在本机对出厂 DTB 执行第一条，或在有 Python 3 的核心板执行第二条。选定 GPIO2_A0–A5 对应的 SDMMC0 主机后，可用 --host 加完整节点路径指定。若驱动通过私有接口控制调压，设备树缺少供电属性也不足以证明硬件不支持。

```sh
python3 check-vqmmc.py board.dtb
python3 check-vqmmc.py /sys/firmware/devicetree/base
```

工具展示 vmmc、vqmmc 的实际 phandle 目标、调压范围、禁用标记和时钟上限，输出候选仍需对照硬件。[7 种合成 DTB 和相同目录树用例](dtb-mock.txt)均已运行。没有对板载稳压器写寄存器。

## 布线限制

按本版制造包对应走线报告核对 R17 两侧时钟总长、各线换层和相邻间距。几何估计未包含核心板、串联器件、卡座和实际电源时序。J8 缺少专用低电容 ESD 阵列，实验室保持防静电。先用 3.3 V High Speed，测得波形和错误率后再试 SDR50。
