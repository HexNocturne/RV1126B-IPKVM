# RV1126B IP KVM

当前发布版为 **C15**，98 × 98 mm 六层单板。前面板保留 BOOT、RESET 和 TF，后面板为 USB 3 Type-B、卧式 24P Type-C、千兆网口和 12 V DC。外接 RK628D 通过 30P FPC 接入。无 PoE。

[下载完整 C15 工程](C15/RV1126B-IPKVM-C15.zip) · [设计说明](C15/README.md) · [可编辑工程](C15/EDA/KVM.eprj3) · [投板复核](C15/Review/Signoff.md) · [裸板打样参数](C15/Prototype/Order.md)

![C15 装配预览](C15/3D/oblique.png)

## 验证范围

C15 用于裸板试装与分区调试。原生 DRC 为 0，四对 MDI 最长 19.073 mm，参考面按项目判据超限为 0。阻抗截面仍有 141 处超出 ±10%，其中 69 处超出 ±20%。35 组差分已补充计算，保留工具的未完整覆盖状态。USB、DP、供电与核心板兼容性尚待实物验证。首焊仅装电源区 13 件。

下载 ZIP 后打开 index.html 查看交互式板图、3D 和 USB 对照。在 C15 目录中可执行 `shasum -a 256 -c SHA256SUMS` 核对解压文件。ZIP 的 SHA-256 为 `e7b91ae1fa10f3e5fb5ae86ba2a0061f42e64ae7aae4d01ce8bb884ce5e1746f`。

[历史 C13 工程和归档](C13/README.md) · [C13 复核方法](C13/verification/README.md)
