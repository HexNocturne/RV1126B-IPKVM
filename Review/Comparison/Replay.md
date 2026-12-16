# 重算两版截面对照

使用 Python 3.11、NumPy 和 SciPy，在 `Review` 目录中运行。示例另建结果目录，保留交付时的表格。

```sh
python3 -B Comparison/compare_slices.py Comparison/Baseline . --out Replay
python3 -B Comparison/refine_crossings.py . --out Replay
python3 -B Comparison/refine_crossings.py . --out Replay --near
```

首条命令核对原生报告、截面输入和已有计算值，再按位置配对。对照表可用 `SliceBaseline.csv` 和 `SliceCurrent.csv` 逐行复查。第二条命令重算粗细网格跨线样本。第三条命令补查细网格距判据不超过本截面粗细差的样本。这些样本包含第二条命令检查的跨线样本，计数不可相加。若希望另存全部二维截面的求解结果，可继续运行以下命令。

```sh
python3 -B Inner.py SliceInput.json Replay/AllCuts.csv
```

`Inner.py` 按层调用内层或外层求解器。在不同系统上，浮点数末位可能有差异。重算时应核对截面总数和各判据的行数。输入哈希中只列当前目录可读到的文件，发布包没有保留全部生成器缓存。

参考面分析使用生产铜形、实际孔径与逐段掩膜，明细见 `ReferenceAll.csv`、`ReferenceConnected.csv` 和 `ReferenceByNet.csv`。原始单段、单参考层的超过 0.05 mm 行数可以在 `../Continuous.csv` 第八列交叉核验。阻抗对照命令不重新提取 Gerber 铜形。
