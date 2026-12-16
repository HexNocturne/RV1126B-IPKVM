# C17 · 将 TF 卡导出为被控电脑的 USB 引导盘

RV1126B 先从自身 eMMC 启动 Linux，J8 里的整张卡作为一个可移动磁盘导出。被控 PC 负责从这个 USB 磁盘引导。无需在卡里安装底板的 Linux 系统。先让底板启动并绑定 gadget，再让 PC 扫描 USB 设备。

**吞吐限制**　C17 采用双电压标注的 SDMMC0，首次启动仍按 3.3 V、50 MHz 四位总线调试，上限 25 MB/s。核实核心板电源后可尝试 SDR50。参见 [UHS-I 模式与引脚核验](SDMMC0.md) 和 [只读状态脚本](mmc-status.sh)。

## 首焊限制与端口选择

**先完成底板供电和掉电复核，再连接主机。** 首轮 U6、U7、R1、R2、C78 均暂不装。J12 的 1、2、3 保持断开。B62 为 USB2_OTG_VBUSDET，芯片级检测建议 2.7～3.3 V，典型 3.0 V。强制设备模式仍依赖有效检测电平。当前可能无法枚举，设置 `dr_mode` 无法替代电气核验。

R1 10 kΩ、R2 14.3 kΩ 均为 1%，C78 100 nF 对地。仅按外部分压，5 V 时约 2.942 V，4.75～5.50 V 计阻差约 2.772～3.263 V。先确认该版核心板 B62 内部分压、漏电、允许电压与关机耐受，再决定是否装入。装好后还要测插拔响应、线损和掉电残压。[瑞芯微硬件设计指南](https://github.com/gsimon75/DeciHD_rockchip_docs/blob/main/rv1126b/RV1126B_Hardware_Design_Guide_V1.0_20250828_CN.pdf)第 76～77 页给出芯片级参考。C76/C77 的串联耦合还需核实核心板已有电容，悬空会断开高速发送通路。

| 单主机配置 | J11 供电 | J12 数据选择 | J12 检测，仅在适配通过后 |
|---|---|---|---|
| J3 九针 USB-B | 外置 RK628D 需要供电时接 1–2 | 4–5 | 1–2 |
| J9 USB-C 普通数据，正反插分别测 | 2–3，确认 VID33 上电 | 5–6 | 2–3 |

仅在断电且拔掉所有 USB 线后改变跳帽，禁止 J12 跨排短接 1–4、2–5、3–6。一次只连一台电脑。J3 使用主机 A 或 C 转九针 B 的数据线，禁止 B–B 直连。J9 仅做普通 USB 外设测试时仍须给 U8、U9 供电。U8.17 由 R28 上拉，U8.8 由 R64/R65 置中，U9 控制 POL。**J1.B56（GPIO7_A4）悬空，删除旧版 GPIO 使能逻辑。** 这套装配不支持 DP 视频验收。后续需要另核 CC、模式切换、桥片和固件。

## 内核与板级设置

- 打开 USB Gadget、configfs、libcomposite、mass_storage、HID、MMC、SDMMC0 和对应 USB3 DRD 控制器及 PHY 驱动。部署脚本需要 root、sh、flock、awk、grep、sync、ls 等。为出厂设备分配合规的 VID/PID。磁盘与复合配置宜使用不同 PID。
- 在实际 BSP 的 DRD 控制器子节点设置 `dr_mode = "peripheral";` 以及 `maximum-speed = "super-speed";`，使能 USB2 和 USB3 PHY、参考时钟、复位及电源域。核对 BSP 中控制器名称、设备角色切换及 VBUS 检测，不盲套其他 SoC 的节点。B62 分压仍待核实。
- J8 的 D1、D0、CLK、CMD、D3、D2 顺序接 B32–B37。B30 高电平开启卡电源，B31 检测插拔。按 [设备树模板](sdmmc0.example.dtsi) 合并到实际 BSP。B30 作为 GPIO0_B0 配置固定稳压器的高有效 EN。A 座 SDMMC1 与 A51 不参与。

### 网络与 ATX 管脚

以下按正点原子两份 V1.1 引脚表与 C17 网表核对。内核应使用对应的 GPIO 控制器与引脚名，勿硬编码全局 GPIO 序号。以下管脚均为 3.3 V 域，脚本不主动操作 GPIO。

| 管脚 | GPIO | 接口设置 |
|---|---|---|
| A26 | GPIO5_B4 | U1.12 PHY_RST 低有效，所有电源稳定后保持低至少 10 ms，再释放并验证 MDIO。RC 仅约 1 ms。|
| A28 / A29 | GPIO5_D0 / GPIO5_D1 | J10.1–2 电源键及 3–4 复位键，高有效。上电、重启和服务退出时保持低，先用表验证。|
| A30 / A31 | GPIO5_D2 / GPIO5_D3 | J10.5–6 电源 LED、7–8 硬盘 LED，经光耦后低有效。配置输入，先断开主板测极性。|

禁用冲突的 SPI1、LCD、PTP 等复用，先验证 PHY 25 MHz 和两端 RGMII 延时。ATX 只接主板前面板的独立信号对，不接 ATX 电源。上电时不要自动触发按键。

## 使用

1. 用单独的读卡器在 PC 上按 [Ventoy 指南](https://www.ventoy.net/en/doc_start.html)准备卡并放入合规 ISO。新安装会重分区，先备份。此包不会自动格式化、改分区或刷写任何介质。
2. 断电选好跳帽，仅连接一个 USB 主机。先供 12 V，完成电源和检测检查后接主机。断电前先弹出磁盘、停止服务并拔主机线。禁止对 J8 自动挂载和本机写入。读取 `lsblk -o NAME,SIZE,TYPE,MOUNTPOINTS`、`ls /sys/class/udc` 和卡的 sysfs 类型，确认目标是专用 SD 卡。先卸载全部分区，关闭打开裸盘的程序、自动挂载服务、其他 gadget 和交换分区。
3. 加载 libcomposite 并挂载 configfs。设置环境变量 VID、PID（十六进制 0xNNNN）、SERIAL 和 UDC，按实际设备设置 CARD（例如 /dev/mmcblk1，不能带 p1）。在底板上用下面的命令。默认是只读的单功能引导盘。

```sh
./kvm-gadget.sh start "$CARD"
./kvm-gadget.sh status
```

4. 被控机从冷启动引导菜单选择 UEFI USB 磁盘。如果 BIOS 只识别 USB 2.0，允许降速枚举。检查输出中的 current_speed，只有处于 configured 且显示 super-speed 才能记录为 5 Gbit/s 枚举。实测速率还受 SD 卡、控制器、Linux BOT、缓存及文件系统限制。
5. 需要复制 ISO 时，先在主机弹出再停止原配置。再次启动必须明确指定读写模式。只读和读写均可选 disk 或 kvm。后者增加键盘和相对鼠标，仍需上层程序写 HID 报告。部分固件对复合设备支持较差，优先用 disk 安装。

```sh
./kvm-gadget.sh stop
./kvm-gadget.sh start "$CARD" rw disk
./kvm-gadget.sh status
# 在主机上写文件、同步、校验，安全弹出磁盘或关机后才执行下一行
./kvm-gadget.sh stop --host-ejected
# 如需键鼠，请切换至复合配置专用 PID
./kvm-gadget.sh start "$CARD" ro kvm
```

读写时禁止拔卡、掉电、切换端口或本机并行访问。脚本启动时检查可见的挂载、交换、块设备持有者和其他 configfs 磁盘，不能排除之后新打开的进程或所有命名空间的竞争。--host-ejected 是操作者确认，不能代替主机落盘。检查 UEFI、Secure Boot、Ventoy 和镜像兼容性，Mac 能用 DP 输入也不能据此推断能从这张卡启动。

## 首件验收

用一张可丢弃的测试卡，在 B、C 正插、C 反插分别记录 UDC 速率和主机拓扑。先做只读引导，再从主机写入大文件并计算 SHA-256，弹出、重新枚举、读回并比对。测试 USB 2.0 回退、热复位、BIOS 冷启动及重启，视频链路独立确认后再做视频并发，保存 dmesg 和协商日志。任何异常先恢复只读。尚未用实板执行这些项目。

[mass_storage 文档](https://docs.kernel.org/usb/mass-storage.html) · [configfs 文档](https://docs.kernel.org/usb/gadget_configfs.html) · [SD Association 总线模式](https://www.sdcard.org/cms/wp-content/uploads/2023/06/SDA_computex2023_Overview.pdf#page=13)

## 可选的上电只读启动

[systemd 单元样例](atk-kvm-boot.service)只会以只读 disk 配置启动。适用于已启用 systemd 的 BSP。为防止旧版并行导出，沿用 `atk_kvm_c12` 目录和 `/run/atk-kvm-c12.lock`，产品字符串使用 C17。脚本路径为 /usr/local/sbin/kvm-gadget.sh，配置为 /etc/atk-kvm-boot.conf，每行一组 KEY=value，填入 CARD、UDC、VID、PID、SERIAL。由 BSP 预加载 libcomposite，预先关闭自动挂载，并按实际设备单元安排 SD 卡和 UDC 就绪后的服务启动。缺卡或 UDC 未就绪会失败，不会代选其他盘。未自动安装或启用服务。使用手动读写前先弹出并停止服务，避免争用。


## 本地复核

在装有 Python 3、sh 和 dtc 的开发机上执行 `python3 -B verify-local.py`。程序只在当前目录创建和清理测试目录。测试用普通文件模拟 configfs、sysfs、UDC、挂载信息、卡和进程锁，未安装服务或访问真实块设备。

- [语法和服务参数](syntax-tests.txt)覆盖 sh、dash、Python 和只读服务的调用结构。未用 systemd-analyze 验证目标系统依赖。
- [设备树测试](dtb-mock.txt)用 dtc 1.7.2 和合成控制器编译模板，验证高有效 GPIO、3.3 V、50 MHz、关闭 UHS，再比较七组 DTB 与目录树输出。缺少厂商 BSP，不代表实际控制器和引脚已生效。
- [MMC 状态模拟](mmc-mock.txt)与 [USB gadget 模拟](mock-tests.txt)覆盖只读默认、拒绝非 SD、挂载、交换和占用检查、HID 描述符长度、读写导出及弹出确认。模拟绕过了真实权限、flock 和块设备检查，未验证 Linux 驱动、实板枚举、断电、吞吐或 UEFI 引导。
