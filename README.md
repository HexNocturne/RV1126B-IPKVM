# RV1126B IP KVM · C13

**裸板工程首样，暂不整板贴装。** [首样步骤与限制](Prototype/README.md)　·　[裸板 Gerber](Prototype/C13-Gerber.zip)　·　[电源首焊定位](Prototype/Power.html)　·　[13 件电源首焊表](Prototype/Power-first.csv)　·　[分阶段装配表](Prototype/Stages.csv)

[嘉立创 EDA 专业版](EDA/KVM.eprj3)　·　[可旋转装配图](3D/3D.html)　·　[复核报告](Review/RESULTS.md)　·　[偏差定位](Review/Review.html)　·　[TF 走线](Review/TF.html)　·　[USB 正反插](Review/USB.html)　·　[TF 安装系统](Linux/README.md)

![C13 装配预览](3D/Preview.png)

## C13 变更

- 保持 C12 全部器件位置、面板、核心板接口和安装孔。98 × 98 mm 单板，六层 JLC06161H-3313，按 ±20% 制造选项，实际报价与可制造性仍需板厂确认。602 个过孔全部为 0.30 mm 钻径，四对 MDI 均无过孔，最长 19.073 mm。
- J3 保留九针通孔封装和引脚孔，拉直 SBT_N，调整 SBR 扇出。J9 调整分支区的 L2、L4、L5 避空，移动 SCR 过孔。两个插向与两端激励均参与模型核算。[USB 比较](Review/Compare.csv)列出的百分比为等效阻抗偏差。
- TF 时钟换层 5 → 4，D0 为 4 → 3，D1 为 3 → 4，时钟加命令和数据总计 25 → 24。最小线隙 0.328 mm。时延相对时钟的最大估算差由 14.022 增到 14.192 ps。上电仍按 3.3 V High Speed 验证。
- 原 76 点中有 5 点进入设计窗口，[原点复测](Review/Track76.csv)和新分段全量筛查各有 71 处超出 ±10%。[原 8 段复查](Review/Original8.csv)和[当前 6 段复查](Review/ReferenceNow.csv)分列。35 组已逐段补算，原生仍不完整，未进行实物验证。
- 首轮留空 U6、U7。C76/C77 与 B62 在核实核心板实物前列为待定。Linux 工具沿用 C12 已有的设备标识和锁名，避免并存两个 gadget。没有下单、写卡或烧录。

## 接被控电脑

| 场景 | 线缆与视频 | J11 | J12 两个帽 |
|---|---|---|---|
| 无 DP Alt Mode | 主机 USB-A 公或 USB-C 公 → 九针 SuperSpeed Standard-B 公接 J3。视频用 HDMI → 外置 RK628D → J2 | 1–2 | 1–2、4–5 |
| USB-C 主机 | 全功能 C–C 线接 J9。DP Alt Mode 目标为两通道 DP 加 USB 3.x，普通 USB-C 主机只能用数据功能 | 2–3 | 2–3、5–6 |

**先拔掉两根 USB 线和 DC 再切换。** J12 顶视时上排 4、5、6，下排 1、2、3。两个帽均横接并且同向，禁止竖接、跨接到两台主机或在写卡时切换。J12 的下排选择 VBUS 检测，上排控制两颗数据开关。不要用 B–B 或 A–A 线。普通四针 USB-B 线只能连接 USB 2.0。J7 独立供电，中心正极 12 V / 1 A。无 PoE 和给笔记本充电的 PD Source。

- 后沿 J3、J9、J7、J4 的顺序不变，前沿保留 SW2、SW1 和 TF。J3 用 [Kycon KUSBX-BS1N9-1-BL30](https://www.kycon.com/Pub_Eng_Draw/KUSBX-BS1N9-x-BL30.pdf)，插口横向中心仍在 Y=82.4 mm，钻孔基准 X 仍为 87.2 mm。金属壳高约 12.9 mm，预计向外伸出 4.21 mm，旧开孔和支柱净距必须实配。
- J1.B71/B72 为发送，B74/B75 为接收。C76/C77 暂按 100 nF 隔直，C75 是旁路。**装配前确认核心板发送端是否已串联隔直电容**。若已有，核对两颗开关的偏置条件后评估改装 0 Ω，避免重复隔直。
- U15 [HD3SS3212](https://www.ti.com/lit/ds/symlink/hd3ss3212.pdf) 与 U5 [TS3USB221A](https://www.ti.com/lit/ds/symlink/ts3usb221a.pdf) 共用 USB_SEL。低选 B，高选 C。U15 的 A0/B0/C0 负责 TX，A1/B1/C1 负责 RX。U5 维持原 D−/D+ 的端到端映射。B62 检测电平按 R1/R2 和 5 V 估算约 3.33 V，需确认核心板输入耐压、原有分压及关机回灌。
- U8 [HD3SS460 表 5](https://www.ti.com/lit/ds/symlink/hd3ss460.pdf#page=19) 按接收端 Pin Assignment D 使用，AMSEL 为低、EN 为高。POL 低走 TXA、RXB，高走 TXB、RXA。J9 仅走 USB 时也必须给 U8 上电并拉高 EN，须核对未协商 DP 时的 AUX、SBU 和视频输入状态。B56 由板级固件控制，未验证自动切换。四通道 DP 不在这个设计模式内。
- J8 已由 SDMMC1 改接 SDMMC0。见 [UHS-I 五档核验](Linux/SDMMC0.md) 与 [板级长度和时延](Review/TF.csv)。优先用 disk 只读模式从预装 Ventoy 的整卡引导，也可显式启用 rw，或选择附带键盘鼠标的 kvm 配置。详见 [Linux 脚本](Linux/kvm-gadget.sh) 与 [启动及验收步骤](Linux/README.md)。当前 Linux 接口采用 USB Mass Storage BOT，未实现 UASP。没有烧录核心板、改写实体卡或给主机安装系统。

## 资料与边界

[正面铜图](Assembly/Top.png)　·　[背面铜图](Assembly/Bottom.png)　·　[面板与排针坐标](Assembly/Panel.csv)　·　[引脚表](Assembly/Pinmap.csv)　·　[线长](Assembly/Lengths.csv)　·　[BOM](Assembly/BOM.csv)　·　[逐位号器件](Assembly/Parts.csv)　·　[3D 来源](3D/Models.csv)

解压后保留 EDA 的同级目录结构。J1 合用一个位号，实际为两只板对板座。J5 为不装的测试位。J3 和 U15 按厂家机械图建立，采购前核库存、引脚朝向与钢网。3D 预览含参数化替代件，未包含真实核心板底面器件、插头包胶及外壳。[裸板文件](Prototype/C13-Gerber.zip)与原生 Gerber 字节一致。原生贴片文件仅供检查，J1 组合位号须拆为两只实物。未向板厂下单。

## 保留电路和上电检查

- J2 在背面，Hirose FH12-30S-0.5SH 下接触，端部按 0.30 mm 复核。用发货清单中的白色 30P 对 30P、0.5 mm 直通排线。棕色 30 转 24 不接。将 J6、J13 所在板边朝上，底面朝向自己时 J2 的 1 脚在右。断电逐脚量通后再接，尤其是 1、2 的 1.8 V I²C 和 29、30 的 5 V。两端触点朝向以实物为准。

J7 为 5.5 × 2.1 mm 中心正极 12 V / 1 A。D4 串联 SS34，2 脚接输入，1 脚向 VIN 供电。J4 保留 LINK-PP LPJG0926HENL，11–14 均为 NC，不支持网线取电。壳体及内置灯未接，另设 LD1、LD2。

U14 为 [TI TPS54302DDCR](https://www.ti.com/lit/ds/symlink/tps54302.pdf)，按手册图 7-1 的 5 V 拓扑设计。EN 悬空自启，省略外部欠压分压及环路测试电阻。C25 为 100 nF，C26、C27 各 10 µF / 25 V。C72 为 BOOT 至 SW 的 100 nF。L5 为 [顺络 MWSA0603S-100MT](https://datasheet.lcsc.com/datasheet/pdf/f576767d5a8a26ea4b89333707d208c3.pdf) 10 µH，C28、C74 各 22 µF / 10 V。R56 为 100 kΩ，R57 为 13.3 kΩ，C73 为 75 pF 前馈。按 5 V × 1.8 A、90% 假设效率和 0.45 V 二极管压降，输入约 0.87 A，留给浪涌和负载波动的余量有限。详见 [电源复核](Review/RESULTS.md)。J5 只留 5 V 测试孔，默认不装，禁止接 12 V。A117–A120 并联供核心板。U11/U12/U13 目标分别为 3.3、1.2、1.0 V。

A10–15、A17、A19–23 为 3.3 V RGMII。A24/A25 为管理总线，A26 控制 YT8531C 复位。稳定后先保持低至少 10 ms，实测 25 MHz、PHY ID、地址和 RX/TX 延迟配置。检查协商到千兆、双向负载与 CRC。网口一次侧和二次侧在布线与内层铺铜中分区，仍需按磁性器件图纸复核爬电、抗浪涌、耐压和安全间距。普通 DRC 无法证明隔离性能。

## ATX 面板与调试

J10 为 2×4、2.54 mm。顶视后面板在右，靠板边的下排自左向右为 1、3、5+、7+，上排为 2、4、6−、8−。按主板说明书逐对接线，不整块盲插 PC 前面板座，禁止接 ATX 24 针电源或 12 V。

| J10 | 主板端 | 核心板 | 作用 |
|---|---|---|---|
| 1 / 2 | Power SW | A28 GPIO5_D0 | 高有效，Q1 和 OK1 模拟按键 |
| 3 / 4 | Reset SW | A29 GPIO5_D1 | 高有效，Q2 和 OK2 模拟按键 |
| 5+ / 6− | Power LED | A30 GPIO5_D2 | OK3 光耦输入，低表示亮 |
| 7+ / 8− | HDD LED | A31 GPIO5_D3 | OK4 光耦输入，低脉冲表示活动 |

两组输出用 MMBT3904 驱动 AQY212S 常开 PhotoMOS，无极性干接点。禁用 SPI1 复用，上电先将输出拉低。先用万用表测试开路、短按和系统重启无误触，再接主板。两路 LED 用 1 kΩ 串阻、反向保护和 LTV-356T-C，输出 47 kΩ 上拉。量取主板实际驱动电平及并接机箱灯后的余量，测试脉冲捕获。USB 和视频可能共地，光隔仅针对这四组端子。

J6 为 UART0 3.3 V TTL，从左到右 TX、RX、GND。SW1 复位，SW2 选启动。J13 是 CS 配置总线，从左到右 SCL、SDA、GND，其上拉为 3.3 V。确认 U7 电平后再连接调试器。


## 视频验证

- RK628D 模式走 I²C3 M1 A100/A101，B118 复位、B114 INT、B113 DET，均为 1.8 V。INT 在模块规格书中标为输入，先保持核心板侧高阻。CSI1 以 CLK0 和四条数据通道工作。先按 720p 测试，逐步验证 1080p、丢帧和热插拔。[Firefly 资料](https://community.t-firefly.com/en/docs/products/accessories/HDMI-TO-MIPI-CSI-RK628D/started)不能证明本 BSP 已支持对应驱动。
- USB-C 模式目标为两条 DP 主通道加 SuperSpeed 和 USB 2.0。U8 AMSEL 接低，U9 比较 CC 电平控制 POL，B56 GPIO7_A4 控制 EN。需确认 U7 的 UFP 内部 Rd、VBUS_MON_U 的 R50/R51 分压、CC 极性、SBU/AUX 接法及 DP 两通道分配。没有独立的协商成功信号接回核心板，不能把插入检测当作已进入 Alternate Mode。须确认固件提供的状态途径和启用时序，必要时改版引出状态。U7 的 Billboard D± 留空，USB 合规性待确认。
- U7 的第 48、49 脚在所附规格表里同名，依据图和文字暂按 D1−、D1+。U6 引脚参考 [移远 SA800U-WF 参考电路第 15 页](https://snapeda.s3.amazonaws.com/media/quectel05242021/Quectel_SA800U-WF_Reference_Design_V1.0.pdf?source=Snapeda.com#page=15)。用户提供的 LT6911UXC Brief 不能确认全部封装、裸焊盘和固件。需向原厂核对这两颗芯片的完整应用图、编程方式、晶振、REXT、HPD/DDC、EDID、各路电源电压与启动顺序。未提供转换芯片固件，也未验证 Mac 正反插和休眠唤醒。
- U6 使用 CSI0 CLK0 四通道，D0、D1、CLK、D2、D3 的 P/N 依次接 B92/93、B89/90、B86/87、B77/78、B80/81。I²C4 M2 A98/A99，复位 B119，IRQ B115，按 1.8 V 经 BSS138 转到 3.3 V。B115 需解除 MCLK 功能。实测电平转换、未供电时漏电、I²C 上升时间及 CSI ECC/CRC 错误。
