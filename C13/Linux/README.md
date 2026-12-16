# 从被控电脑引导 TF 卡

RV1126B 先从自身 eMMC 启动 Linux，J8 里的整张卡作为一个可移动磁盘导出。被控 PC 负责从这个 USB 磁盘引导。无需在卡里安装底板的 Linux 系统。底板必须在 PC 开始扫描 USB 设备前完成启动与枚举。

**吞吐限制**　C13 采用双电压标注的 SDMMC0，首次启动仍按 3.3 V、50 MHz 四位总线调试，上限 25 MB/s。核实核心板电源后可尝试 SDR50。参见 [UHS-I 模式与引脚核验](SDMMC0.md) 和 [只读状态脚本](mmc-status.sh)。

## 内核与板级设置

- 打开 USB Gadget、configfs、libcomposite、mass_storage、HID、MMC、SDMMC0 和对应 USB3 DRD 控制器及 PHY 驱动。部署脚本需要 root、sh、flock、awk、grep、sync、ls 等。为出厂设备分配合规的 VID/PID。磁盘与复合配置宜使用不同 PID。
- 在实际 BSP 的 DRD 控制器子节点设置 `dr_mode = "peripheral";` 以及 `maximum-speed = "super-speed";`，使能 USB2 和 USB3 PHY、参考时钟、复位及电源域。核对 BSP 中控制器名称、设备角色切换及 VBUS 检测，不盲套其他 SoC 的节点。B62 分压仍待核实。
- J8 的 D1、D0、CLK、CMD、D3、D2 顺序接 B32–B37。B30 高电平开启卡电源，B31 检测插拔。按 [设备树模板](sdmmc0.example.dtsi) 合并到实际 BSP。不要继续使用 C10 的 A 座 SDMMC1 及 A51 检测设置。
- 用 J9 时 J11 要给视频前端供电，J12 选 C，启用 U8 的 B56 / GPIO7_A4，实测 POL 随翻转变化。只有 USB 数据时也需要使能 U8。DP 通道和 AUX 必须由视频端固件配合协商，脚本不操作这些 GPIO。

## 使用

1. 用单独的读卡器在 PC 上按 [Ventoy 指南](https://www.ventoy.net/en/doc_start.html)准备卡并放入合规 ISO。新安装会重分区，先备份。此包不会自动格式化、改分区或刷写任何介质。
2. 断电选好跳帽，仅连接一个 USB 主机。先供 12 V。禁止对 J8 自动挂载和本机写入。读取 `lsblk -o NAME,SIZE,TYPE,MOUNTPOINTS`、`ls /sys/class/udc` 和卡的 sysfs 类型，确认目标是专用 SD 卡。先卸载全部分区，关闭打开裸盘的程序、自动挂载服务、其他 gadget 和交换分区。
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

用一张可丢弃的测试卡，在 B、C 正插、C 反插分别记录 UDC 速率和主机拓扑。先做只读引导，再从主机写入大文件并计算 SHA-256，弹出、重新枚举、读回并比对。测试 USB 2.0 回退、带视频并发、热复位、BIOS 冷启动及重启，保存 dmesg 和协商日志。任何异常先恢复只读。尚未用实板执行这些项目。

[mass_storage 文档](https://docs.kernel.org/usb/mass-storage.html) · [configfs 文档](https://docs.kernel.org/usb/gadget_configfs.html) · [SD Association 总线模式](https://www.sdcard.org/cms/wp-content/uploads/2023/06/SDA_computex2023_Overview.pdf#page=13)

## 可选的上电只读启动

[systemd 单元样例](atk-kvm-boot.service)只会以只读 disk 配置启动。适用于已启用 systemd 的 BSP。脚本路径为 /usr/local/sbin/kvm-gadget.sh，配置为 /etc/atk-kvm-boot.conf，每行一组 KEY=value，填入 CARD、UDC、VID、PID、SERIAL。由 BSP 预加载 libcomposite，预先关闭自动挂载，并按实际设备单元安排 SD 卡和 UDC 就绪后的服务启动。缺卡或 UDC 未就绪会失败，不会代选其他盘。未自动安装或启用服务。使用手动读写前先弹出并停止服务，避免争用。
