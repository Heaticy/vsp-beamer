# Templates

本目录包含 13 份完整的 VSP-Beamer 模板。教学默认用 `tutorial-red-shtu`，报告默认用 `report-red-shtu`；`classic-shtu` 提供上海科技大学官方 PPT 模板风格，正文斜带默认上科大红，可整份或逐页换成学院色。另有品牌演示和电路风格模板。无品牌模板不推荐，仅在用户明确要求不使用上海科技大学品牌时选用。所有文件均可通过根目录 Makefile 独立编译：

```bash
make render INPUT=templates/tutorial-red-shtu.tex OUTPUT=/tmp/tutorial-red-shtu.pdf
```

模板是正常、可直接编辑的 Beamer 源文件。
