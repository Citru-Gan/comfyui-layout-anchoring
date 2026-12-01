# COUPLE布局锚定

本仓库提供ComfyUI节点、两份通用工作流、评价规范、逐项判定与统计复现材料，用于研究Illustrious系列模型中的颜色绑定和人物布局。

## 使用入口

- 固定参考色：4_layout_anchoring/workflows/COUPLE_Layout_Anchoring_Fixed_Colour.json。
- 预览估色：4_layout_anchoring/workflows/COUPLE_Layout_Anchoring_Preview_Colour.json。
- 安装和运行说明见4_layout_anchoring/README.md；完整提示与参数见5_inputs_and_records/experiment_configuration.md。

选择本机模型、正向提示和种子即可使用相应模板。两个模板共用同一正向提示输入。原Prompt Control插件是外部依赖，不被本仓库覆盖。

## 数据与统计

GPT逐项表有1400条观察；人工逐项表有176条观察，对应41对、82张图像，其中164条为完整观察，12条为带参考线的泄漏补判。公开的是逐项选项及既有人物对应标记；原始回答、答卷、自由文字及图像由作者保存。

公开图像编号采用IMG_实验_检查点_方法_Snnn。S001—S050与真实随机种子的对应不变。同一图像的GPT与人工观察共用同一图像编号；问卷任务编号保留匿名显示用途。详细范围和字段见5_inputs_and_records/judgments下两份说明。

[实验B派生分析索引](5_inputs_and_records/analysis/README.md)包含十二个条件—方法组合共600张图像的派生结果，每组50张，包括300张COUPLE和300张Baseline。其中300张COUPLE复用已有1400条GPT逐项表中的图像编号；300张Baseline在索引中公开派生结果，其逐项判定由作者保存。原`6_statistics/`文件涉及2050个逻辑图像编号，与新索引取并集后共有2350个独立编号。

公开人工范围仍为41对、82张图像，不覆盖论文中的全部人工分析。公开子集之外的人工记录及固定实验B人工样本的一致性计算明细由作者保存。

从仓库根运行：

~~~text
python 6_statistics/scripts/reproduce_statistics.py
~~~

程序复算4、8、2、32项比较族及全50张描述量，并核对参考结果。数据保留失败、未定及不利结果。完整统计规则见6_statistics/README_zh-CN.md。

实验B表15的描述量从仓库根单独运行：

~~~text
python 5_inputs_and_records/analysis/reproduce_experiment_b.py
~~~

该程序从600张派生索引复算表15的计数、分母和描述比例，并核对十二组汇总；不重新判断图像或进行显著性检验。构图无效、未定及不利结果均予保留。字段、资格规则和计数口径见[analysis说明](5_inputs_and_records/analysis/README.md)。

公开编号和数据文件不包含执行日期与评价批次字段。原始执行记录与来源映射由作者保存。

## 其他材料

1_evaluation_specs为评价提示与结构；2_evaluation_programs为校验程序、人工表单源码/任务配置和参考线工具；3_attention_diagnostics为统一热图入口、两种诊断实现和21份实际运行配置；4_layout_anchoring为方法节点与两份工作流。

人工材料不包含图像、data.js或生成后的规则网页。统一诊断模板通过软件检查，21次实际诊断的输入另列在归档配置中；本仓库整理不重新生成实验图像。环境、文件来源哈希和许可见ENVIRONMENT.md、PROVENANCE.json、SHA256SUMS.txt及NOTICE.md。
