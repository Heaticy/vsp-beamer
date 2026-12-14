# Themes

共有十三个主题入口。默认选用上海科技大学品牌主题：

- `tutorial-red-shtu`：教学和习题课默认主题
- `report-red-shtu`：论文、项目和正式报告默认主题
- `classic-shtu`：上海科技大学官方 PPT 模板风格。封面、章节页和尾页固定为红色渐变；正文页为官方斜带版式（左上实色三角与白色校徽校名、浅色斜带、白色右对齐标题、底部同色校园剪影与校训），校徽、校名和校园剪影等品牌素材为矢量 PDF。斜带默认为上科大红；可用 `\usetheme[blue]{classic-shtu}` 改变默认颜色，或用 `\VSPclassiccolor{<color>}` 从下一页起换色。颜色可选 `red`、`blue`（信息学院，别名 `sist`）、`green`（物质学院，`spst`）、`orange`（生命学院，`slst`）、`purple`（创管学院，`sem`）和 `cyan`（创艺学院，`sca`）。
- `presentation-blackred`：上海科技大学演示黑红版，上科大红 `#A40006` 配金色；封面、章节页、尾页使用黑红渐变、校徽、校名、校训与校园剪影，正文页带校徽与进度页脚，并提供 `\VSPstat`、`\VSPmark`、`\VSPchip`、`\VSPsteps`、`\VSPmeter` 组件
- `presentation-bluepink`：演示蓝粉版，樱花粉 `#C2566A` 配月白蓝 `#4F78A8`，封面为蓝到粉渐变
- `presentation-lightred`：演示浅红版，珊瑚浅红 `#DB2F23` 配扶光色 `#C9764A`／`#F7BD98`，封面为深红到浅红渐变
- `tutorial-tech-dark`：电路风格深色教学，取自 SI100B 课程幻灯片；近黑蓝底、PCB 走线标题栏、矢量校徽校名与圆角卡片式提示框，统一使用 Latin Modern 与 Noto Sans CJK SC，提供 `\VSPstat` 数字卡片与 `VSPcard` 图片卡片
- `tutorial-tech-light`：电路风格浅色教学，浅灰底，版式与组件同 `tutorial-tech-dark`

无品牌主题不推荐，仅在用户明确要求不使用上海科技大学品牌时选用：

- `tutorial-red-no-shtu`
- `report-red-no-shtu`
- `tutorial-purple`
- `tutorial-nailong`
- `report-nailong`

共享实现位于已提交的 `beamerthemeVSP.sty`，其唯一编辑源为 `../src/core/*.tex`（按 `../scripts/sync-sources.py` 固定顺序拼接生成；修改后运行 `make sync-sources` 显式更新，`make check` 与构建打包对不一致报错，不会自动覆盖）。其他主题保持原入口，单文件分发与版面基线不变。在文稿中使用：

```tex
\usetheme{tutorial-red-shtu}
\VSPsetspeaker{Presenter Name}{School or team}
```

仓库 Makefile 会自动设置 `TEXINPUTS`。`\VSPsetspeaker[Speaker]{姓名}{详情}` 为所有主题提供统一的封面演讲者组件，并同步 Beamer 的 `\author`/`\institute`；旧写法仍兼容。`\VSPsetupfootline{课程与节次}{年份}{主讲者}` 设置页尾三格信息栏，无背景图的主题变体逐页展示并在尾页底部同步展示，shtu变体因背景图占据页底而仅在尾页底部展示。在其他工程使用时，推荐先安装用户级运行时包：

```bash
make install
# 任意目录中的文稿均可直接使用 \usetheme{tutorial-red-shtu}
```

也可以手工保持当前目录结构使用仓库源码。安装包会提供共享主题、十三个主题入口、背景、Logo、电路插画和 Nailong 图片；不会安装模板、practice、Agent Skill 或系统字体。Noto CJK SC 是前置依赖（Debian/Ubuntu：`fonts-noto-cjk`）。已安装运行时通过 `vsp-beamer update` 升级，仓库 checkout 通过 `make upgrade` 升级。
