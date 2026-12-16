# 中点与实际孔盘位置

[全板定位](../index.html) · [中点及补点数据](LandReview.csv) · [两版分组统计](MultiCompare.csv) · [判据与整链路结果](Signoff.md)

本版按新走线分段计算的中点均在 ±20% 范围内。仍需核对原版坐标与四分点。见 [原坐标复查](Fixed.csv) 和 [优先复核](Signoff.md)。钻孔中心无法直接按平面传输线估算。详见 [孔区静电分析](DrillEvidence.md)。
 
- 同网贴片焊盘按同面矩形外框计，落入外框时边距为负。孔编号为 [过孔表](Vias.csv) 从零起的数据行，距孔盘外沿不满 0.10 mm 的单列。该距离只用于区分位置。单端列按两倍单线阻抗记录，不能据此确认整对的差模阻抗。
- 先核验两个四分点均超限的过渡区以及仅有一个补点可解的孔区。上游与下游焊盘、孔壁和参考铜需放在同一个端口模型下求解。在受约束的标准焊盘上，仅缩焊盘、移采样点或把单臂代理视作双臂通过均不可取。

## 两版补点

沿用同一套几何提取和求解程序。C16 的 1512 个有效补点中有 137 个超出 ±20%，分布在 115 段。C17 的 1517 个有效补点中有 69 个超出 ±20%，分布在 60 段。两版分别有 28 和 29 个未解点。原始分段、位置和总数随改线而变，这里仅对比分布。单点是否改善看[中点逐项对应](Comparison/SliceComparison.md)，两类样本分列。

在工程副本的 Review 下执行 `python3 LandReview.py` 重建清单。C16 的补点输入与结果在 Comparison/Baseline 下。用 `python3 MultiSlice.py --input Comparison/Baseline/MultiSliceInput.json --si Comparison/Baseline/Cfit-si.json --ipc Comparison/Baseline/board.356 --gerber Comparison/Baseline/C16-Gerber.zip --out Replay16` 可复算旧版冻结截面。旧版制造文件未随包附带，脚本仅对实际存在的输入文件校验散列。[输入摘要](Versions.json)中保留两版制造文件的 SHA-256。
