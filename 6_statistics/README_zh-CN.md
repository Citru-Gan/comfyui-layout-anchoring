# 论文统计复现材料

本包从已确认的逐图判定与配对输入计算论文统计结果，包含实验A的4项和8项比较族、实验C1的2项同图比较，以及COUPLE布局锚定方法的32项比较。各族分别进行Holm校正。另重现全部50张输出的构图与属性同时成功描述。

本包已完成一次迁移目录运行，四个比较族及全部输出描述均与既有结果一致。验证记录见[VERIFICATION.md](VERIFICATION.md)及[运行回执](results/validation_report.json)。

## 运行

使用Python 3.10或更新版本，仅需标准库。在本目录执行：

```text
python scripts/reproduce_statistics.py
```

程序自动定位本包的data和expected目录，将本次计算结果写入results。无需访问网络、安装第三方库或连接图像生成与评价服务。原始输入和对照结果保持不变。

## 计算与验证

- 实验A从600条同种子配对记录重建合格配对及四格计数，两组比较分别按4项和8项校正。
- 实验C1从100条图像判定重建两个方法条件内的属性—人物分离比较。每对是同一图像的两项判定。
- 布局锚定比较从1,400条图像判定按条件与实际种子连接，核对700对索引，并计算32项比较。零合格配对保持不可估计，仍占比较族大小。
- 全部50张描述分别保留确认成功、确认失败、未定及资料或技术缺失，并计算逐图状态、逐对转移和单侧汇总。
- expected保存既有结果供末端核对。程序先从data计算，再逐项比对四格、分母、差值、原始与显示区间、原始和Holm校正后的p值。
- 整数、标识和类别须一致；浮点比较使用程序中声明的严格容差。验证回执报告最大差异及任何不一致，失败时进程返回非零状态。

复现的起点是已经保存的图像判定；此程序不生成图像、不调用视觉语言模型，也不重新判断图像中的颜色或人物。它验证这些输入是否得到相同的统计结果。

## 材料

| 目录 | 内容 |
|---|---|
| data | 逐图判定、配对和固定分析方案 |
| expected | 既有逐项统计结果与全部50张描述的对照值 |
| scripts | 相对路径运行器及统计计算 |
| results | 本次重新计算的结果与验证回执 |

data中的native表示COUPLE，method表示COUPLE布局锚定方法。这两个计算标识不表示Baseline；Baseline仅用于实验A相应方法比较。模型和比较标识保留输入记录中的稳定键。

同一图像在输入与结果文件中使用相同的公开IMG_编号，评价编号和配对编号连接相应记录。评价模型与推理设置保留。目录路径与运行说明均针对本包；编号、输入字段和状态见DATA_DICTIONARY.md。

## 统计约定

成功率差按比较中列明的顺序计算。布局锚定比较将method列在前，native列在后；构图失败和泄漏的减少量采用相反差序，因此正值表示改善。C1同图比较以属性为第一项、人物分离为第二项。

置信区间为Bonett–Price调整Wald的逐项95%区间，同时保存未截断区间和限制在±100个百分点内的显示区间。显著性依据相应比较族的Holm校正结果。零不一致对且有合格配对时精确p值为1；无合格配对的统计量保留为空，不能写成已检验且p=1。未定比例的描述界限不是置信区间。

分析方案保留其相对于描述汇总和推断计算的实际固定顺序，以及是否预注册的信息。

## 方法来源

- McNemar, Q. (1947). Note on the sampling error of the difference between correlated proportions or percentages. https://doi.org/10.1007/BF02295996
- Bonett, D. G., & Price, R. M. (2012). Adjusted Wald confidence interval for a difference of binomial proportions based on paired data. https://doi.org/10.3102/1076998611411915
- Holm, S. (1979). A simple sequentially rejective multiple test procedure. https://www.jstor.org/stable/4615733
