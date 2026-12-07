# 气候变率与绿电算力协同

本仓库提供我国八大算力枢纽历史规划评估的数据和分析代码。研究利用
1951—2025年风电、光伏和入流型水电供给情景，分析地区间气候关系如何影响
任务跨区协同、延期执行和备用绿电需求。

## 运行方法

建议使用Python 3.10及以上版本，并安装所需依赖：

```bash
python -m pip install -r requirements.txt
python verify_package.py
python materials/reproduce.py --check
python figures/make_figures.py
```

两个校验命令检查文件完整性；绘图命令从随附表格生成五张数据图。
重新计算任务交付、时期匹配和分块留出结果，请运行：

```bash
python materials/reproduce.py --run
```

结果写入materials/recomputed。完整计算可能需要较长时间。本次发布检查了
文件完整性及程序入口，没有在整理发布包时重跑全部历史实验。

## 数据与方法

materials/data保存75年×52周×8枢纽×3能源的供给数组、固定任务方案及随机化
结果；materials/study保存分析程序；materials/tables保存研究结果；
materials/provenance说明电源权重和标定方法；figures保存绘图程序及源数据。

供给值采用固定工程情景的归一化能量单位。水电按固定尺度的河流入流量估计。
八个枢纽在分析中分别保留，气候分组仅用于指定的历史年份重排。

可执行流程从附带的派生供给数组和任务方案开始。原始气象、水文产品可从
DATA_SOURCES.md列出的提供方取得。49,999次年份重排和9,999次循环位移的
完整数值结果已经提供，其生成过程不在本次公开运行入口内。

## 许可与引用

原创代码和文档采用MIT许可，派生研究数据采用CC BY 4.0许可，上游署名义务
与权利保留；Roboto字体采用Apache 2.0许可。引用时请注明所用commit或release，
并致谢上游数据提供方。文章发表后补充正式引文。
