# C13 离线复核

C13 目录保留 [C13 原始交付 ZIP](../RV1126B-IPKVM-C13.zip) 和解压后的全部文件。本目录仅为复核配置，未修改 ZIP 或 SHA256SUMS。ZIP 的 SHA-256 为 `f4636980e173bbe27e627e7e1268a2e12016f6d0a38512a2fd4a93bb10f84c1f`。使用 [jlc-pcb-cli](https://github.com/HexNocturne/jlc-pcb-cli) 中的三个只读检查，从C13 目录运行。

~~~sh
scripts="${JLC_PCB_SKILL:-$HOME/.codex/skills/jlc-pcb-cli}/scripts"
python3 "$scripts/check-release.py" RV1126B-IPKVM-C13.zip --root . \
  --glb 3D/KVM.glb --viewer 3D/3D.html --substrate FR4
python3 "$scripts/check-channel-matrix.py" verification/channels.json \
  Review/Channels.csv --baseline Review/C12-Channels.csv
python3 "$scripts/check-si-evidence.py" verification/evidence.json \
  Review/Cfit-si.json Review/Evidence.csv
~~~

- 归档应匹配含校验清单的 117 个文件，离线 GLB 一致，板芯有 7,128 个壁面三角形。工作目录只比对归档内的路径。
- [通道配置](channels.json) 按 J3 的 TX/RX 以及 J9 正反插的 TX/RX 共 6 条路径、2 个激励端、3 档焊盘系数和 3 档边沿核对共 108 个工况。按 90 Ω 和 CSV 中舍入后的极值重算。以 0.002 个百分点过滤舍入扰动后，28 个工况较 C12 变差。这里不对负载敏感性情景设通过门槛。局部截面、端到端等效阻抗偏差和板厂制造选项分开判读。
- [补算配置](evidence.json) 绑定原生报告散列。应返回 **退出码 2 并输出 incomplete 报告**。35 组差分对中，148 项原生通过，其余 787 个截面和 59 个换层点均有对应数据，71 个折算截面超出设计窗口。若只有标准错误输出，先排查报告版本与行对应关系。

这些检查复核已归档的记录。修改 PCB 后须重新导出对应的制造文件、检查报告和补算表。首样范围与未决项见[首样说明](../Prototype/README.md)和[设计复核](../Review/RESULTS.md)。
