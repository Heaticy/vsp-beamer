# VSP-Beamer

VSP-Beamer 是一套 VSP 风格的 LaTeX Beamer 主题、模板和完整示例仓库，适合中文教学课件、论文汇报、项目介绍和正式答辩。仓库使用 `make + latexmk + XeLaTeX` 构建。

视觉体系包括红色、紫色和奶龙黄色配色，统一的章节过渡页、标题层级、青绿色分隔线、紧凑页脚、块环境、代码样式和 16:9 页面布局。

## 支持范围

VSP-Beamer 仅维护 Linux。Ubuntu/Debian 是 CI 和发布验证的参考环境；其他 Linux 发行版需要自行提供等价的 TeX Live、GNU 工具和 Noto CJK 系统字体。macOS 和 Windows 不在支持范围内。

## 环境要求

- GNU Make
- TeX Live 2022 或更新版本
- XeLaTeX、Beamer、CTeX、TikZ、`latexmk`
- Python 3（标准库）与 `mutool`（`mupdf-tools`，用于 `layout-check` 与 PDF 审计）
- 西文使用 TeX Live 自带的 Latin Modern
- 中文使用系统安装的 Noto CJK SC（Ubuntu / Debian：`fonts-noto-cjk`）

Ubuntu / Debian：

```bash
sudo apt install make latexmk texlive-xetex texlive-lang-chinese texlive-latex-extra \
  fonts-noto-cjk mupdf-tools poppler-utils imagemagick jq python3
```

## 快速开始

构建全部模板和 practice：

```bash
make
```

执行严格检查（含 `layout-check` 基线对比与 PDF 审计）：

```bash
make check
```

单独对比 v0.4.0 布局基线（`tutorial-red-shtu`、`tutorial-tech-light`、`tutorial-tech-dark`）：

```bash
make layout-check
```

执行完整发布检查并生成 TDS 包：

```bash
make release
# build/vsp-beamer-0.6.1.tds.tar.gz
```

修改 `src/core/*.tex` 或 `templates/*.tex` 后，显式同步公共主题与 Skill 模板快照（`make check` 与构建打包在不一致时会报错，不会自动覆盖）：

```bash
make sync-sources
```

编译单份文稿：

```bash
make render INPUT=templates/tutorial-red-shtu.tex OUTPUT=/tmp/tutorial-red-shtu.pdf
make render INPUT=practice/Report-4DGS/Report-4DGS.tex OUTPUT=/tmp/Report-4DGS.pdf
```

省略 `OUTPUT` 时，产物写入 `build/` 下与输入文件相同的相对路径：

```bash
make render INPUT=templates/report-red-shtu.tex
# build/templates/report-red-shtu.pdf
```

列出所有参与全量构建的文稿：

```bash
make list
```

## 用户级安装与升级

完整 Git 仓库仍是主要交付物；用户也可以把主题和运行时素材安装到自己的 `TEXMFHOME`，从仓库外编译文稿：

```bash
make install
make status
make verify-install
```

安装只写用户目录，不需要 `sudo`，也不会复制或覆盖模板、practice 或用户文稿。安装内容包括十三个主题入口、共享主题、背景、Logo、电路插画和 Nailong 素材；Noto CJK 是系统前置依赖，不会重复打进 TDS 包。卸载和回滚使用：

```bash
make rollback
make uninstall
```

仓库内升级需要 Git remote，并且只接受无本地修改的 fast-forward：

```bash
make upgrade
```

已经安装到用户目录时，可以从本地 clone 升级，或在配置了 remote 的情况下从远程升级：

```bash
vsp-beamer update --from /path/to/vsp-beamer
vsp-beamer update
```

安装管理器会保留上一份运行时版本，升级前后都验证主题、字体和代表性文稿；失败时恢复旧版本。`make` 默认每天最多检查一次 Git upstream，检查失败或离线不会影响构建；关闭提示：

```bash
VSP_SKIP_UPDATE_CHECK=1 make
```

## 离线网页演示

排版仍由 XeLaTeX 和 Beamer 完成。导出器用 `mutool run`（MuPDF 1.23+）读取 PDF 页标签与链接，用 `pdftocairo`（`poppler-utils`）把每页转换成 SVG，无需 pip 或 Node.js。只导出可信文稿和本地动画。

```bash
make html INPUT=templates/presentation-bluepink.tex
# build/html/presentation-bluepink/index.html；可用 OUTPUT=目录 指定位置，ZIP=talk.zip 同时打包
vsp-beamer html slides.pdf --base-dir ./source --output ./show --zip talk.zip --transition fade --title '报告'
```

未安装时把 `vsp-beamer` 换成 `./scripts/vsp-beamer`。`.tex` 输入会先在临时目录中编译；已有 PDF 可用 `--base-dir` 指向原文稿目录。将整个输出目录一起分发，或使用 `--zip` / `ZIP=` 打包，解压后打开 `web/index.html` 离线播放，PDF 保持静态回退。方向键、空格、翻页键、点击画面左 1/3 后退、其余区域前进（避开交互控件）或滑动切页，`Home`/`End` 跳首尾，`F` 全屏，`G` 总览，`Esc` 退出总览或全屏，`#3` 定位 PDF 第 3 页；视频解码失败时露出静态封面，翻页失败可重试，媒体元素支持 `data-src`/`data-poster`。`make check` 会自动执行 `make web-check` 核对 WebMotion 离线包。

`--output` 请使用新目录、空目录或本版管理的专用目录；遇到 v0.6.0 旧目录或混入未管理文件时请更换输出目录。`--zip`（或 `ZIP=`）建议放在输出目录之外，避免覆盖其他 ZIP。
在 frame 内添加可选媒体，最后一个参数是 PDF 中保留的静态内容，其完整盒子决定网页覆盖位置。请让动画和静态图宽高比一致：

```tex
\VSPtransition{slide}
\VSPvideo[loop=1&autoplay=1&muted=1&controls=0]{media/clip.mp4}{%
  \includegraphics[width=.45\linewidth]{media/clip.png}}
\VSPhtml[bg=white]{media/flow/index.html}{%
  \includegraphics[width=.45\linewidth]{media/flow/poster.png}}
```

转场可选 `fade`（默认）、`slide`、`none`。视频默认值如上，浏览器可能阻止有声自动播放。HTML 背景可选 `white` 或 `transparent`；使用自包含动画或通过相对路径声明本地图片、脚本和样式，避免依赖网络、动态加载或 `fetch`。相邻同标签 PDF 页视为同一 frame 的 `\pause` / `<2->` 步骤：只淡入新 SVG，保留位置和配置不变的媒体。iframe 在载入和切步时收到 `postMessage` 数据 `{type: "vsp-slide-step", frame, step, totalSteps}`，`step` 从 1 开始。动画独立打开时也应能自动播放。

## 目录结构

```text
src/core/               公共层唯一编辑源，按 scripts/sync-sources.py 固定顺序拼成 themes/beamerthemeVSP.sty
themes/                 已提交的共享单文件主题与 13 个主题入口
templates/              13 份完整、可直接编辑的标准模板（Skill 快照来源）
practice/               完整内容型演示及其本地素材
shared-assets/          Logo、背景和示例图片
skills/vsp-beamer/      Agent Skill 入口
docs/                   开发和主题说明
build/                  PDF 构建产物，不提交
.beamer-cache/           LaTeX 中间文件，不提交
VERSION                 当前发行版版本（v0.6.1）
scripts/                源码同步、PDF 审计、布局基线对比、更新检查和安装管理器
```

## 模板

默认选用上海科技大学品牌主题：教学用 `tutorial-red-shtu`，报告用 `report-red-shtu`，需要学校官方 PPT 模板风格时用 `classic-shtu`。无品牌主题不推荐，仅在用户明确要求不使用上海科技大学品牌时选用。

| 文件 | 主题 | 场景 |
| --- | --- | --- |
| `templates/tutorial-red-shtu.tex` | `tutorial-red-shtu` | 默认教学：上海科技大学品牌背景 |
| `templates/report-red-shtu.tex` | `report-red-shtu` | 默认报告：上海科技大学品牌背景、居中标题块 |
| `templates/classic-shtu.tex` | `classic-shtu` | 上海科技大学官方 PPT 模板风格：红色渐变封面、章节页和尾页，正文页为斜带版式（默认上科大红，可选学院色），品牌素材为矢量 PDF |
| `templates/presentation-blackred.tex` | `presentation-blackred` | 上海科技大学演示黑红版：黑红渐变封面、校徽校名与校园剪影、章节议程、进度页脚、数据组件 |
| `templates/presentation-bluepink.tex` | `presentation-bluepink` | 演示蓝粉版：蓝到粉渐变封面、校徽校名与校园剪影、章节议程、进度页脚 |
| `templates/presentation-lightred.tex` | `presentation-lightred` | 演示浅红版：深红到珊瑚浅红渐变封面、校徽校名与校园剪影、章节议程、进度页脚 |
| `templates/tutorial-tech-dark.tex` | `tutorial-tech-dark` | 电路风格深色教学：近黑蓝底、PCB 走线标题栏、矢量校徽校名与圆角卡片 |
| `templates/tutorial-tech-light.tex` | `tutorial-tech-light` | 电路风格浅色教学：浅灰底，版式与 `tutorial-tech-dark` 相同 |
| `templates/tutorial-red-no-shtu.tex` | `tutorial-red-no-shtu` | 无品牌红色教学（不推荐） |
| `templates/report-red-no-shtu.tex` | `report-red-no-shtu` | 无品牌红色报告（不推荐） |
| `templates/tutorial-purple.tex` | `tutorial-purple` | 无品牌紫色教学（不推荐） |
| `templates/tutorial-nailong.tex` | `tutorial-nailong` | 无品牌奶龙黄色教学（不推荐） |
| `templates/report-nailong.tex` | `report-nailong` | 无品牌奶龙黄色报告（不推荐） |

两款 `tutorial-tech` 都保留 Latin Modern Sans / Mono 的光学字号，中文使用 Noto Sans CJK SC 的 Regular 和 Bold。代码列宽遵循字体实际字宽。两款也默认启用 `balancedlines`：较宽的左对齐段落避免只留一两个字在末行，居中的多行段落尽量平衡。其他主题的换行规则不变，直接使用 `\usetheme[balancedlines]{VSP}` 可启用。

每份模板均包含封面、目录、章节页、固定标题、双栏/三栏、图片、列表、引用、代码和尾页。

## Practice

| 文件 | 内容 |
| --- | --- |
| `practice/Tutorial-CS100-r1/CS100-r1.tex` | CS100 Recitation 1 About Linux |
| `practice/Tutorial-SI100B-pj-intro/Project-00-Intro.tex` | SI100B RISC-V miniCPU Project |
| `practice/Report-4DGS/Report-4DGS.tex` | ISSCC 2026 4DGS Processor |
| `practice/Report-4DSloMo/Report-4DSloMo.tex` | 4DSloMo 与 LoRA |
| `practice/Report-MaskGaussian/Report-MaskGaussian.tex` | MaskGaussian |

所有图片已经保存在仓库中，完整 practice 可以离线编译。

## 持续集成

GitLab CI 会执行 `make release`，检查版本元数据、全部 XeLaTeX 日志和 PDF 页面，并生成 TDS 发布包。无论作业成败，`build/**/*.pdf` 和 `build/*.tds.tar.gz` 中已经生成的文件都会作为 artifact 保留 14 天；本地 `build/` 和 `.beamer-cache/` 不提交。GitHub 仓库不运行 Actions。

## Agent Skill

仓库随附完整的 `vsp-beamer` Skill bundle，可处理规划、素材检查、TeX 生成或迁移、XeLaTeX 渲染、PDF 审计、主题调整、回修、恢复和最终导出。

完整流水线：

```text
plan → assets → generate → render → audit → polish → export
```

支持 `vsp-beamer:<capability>` 和短别名 `vb:<capability>`：

```text
plan  start  resume  generate  render
audit theme  assets  export    polish
```

根入口位于 `skills/vsp-beamer/SKILL.md`。每项能力也可以通过 `skills/vsp-beamer/skills/<capability>/SKILL.md` 独立执行；Skill 内含十三份模板快照（由 `templates/*.tex` 通过 `make sync-sources` 同步）、五份 practice 摘要和十项能力评测集。

## 主题使用

```tex
\documentclass[aspectratio=169,10pt]{beamer}
\usepackage[UTF8,fontset=none]{ctex}
\usetheme{tutorial-red-shtu}

\title[Short title]{Presentation title}
\subtitle{Subtitle}
\VSPsetspeaker{Author}{Institute}
\date{}

\begin{document}
\VSPtitleframe

\section{Overview}
\begin{frame}{Content}
  Hello, VSP-Beamer.
\end{frame}

\VSPendframe{Questions and discussion}
\end{document}
```

主题共享实现位于已提交的 `themes/beamerthemeVSP.sty`（唯一编辑源为 `src/core/*.tex`，按 `scripts/sync-sources.py` 固定顺序拼接，保持单文件分发与版面基线不变；其他主题保持原入口）。`\VSPsetspeaker[Speaker]{姓名}{详情}` 统一设置封面的标签、姓名和详情，同时同步标准 Beamer `\author`/`\institute` 元数据；直接使用 `\author` 和 `\institute` 仍然兼容。强调样式对齐 Marp：`\alert{...}` 渲染主题色加粗（对应 `**strong**`），`\textbf{...}` 保持标准加粗语义不变色。正文段落之间有 6pt 段间距且首行不缩进。代码排版提供 minimus 兼容接口：行内代码用 `\code{...}`（自带浅色底），代码块用 `\begin{Code}*[语言] \lstinputlisting{...} \end{Code}` 读入外部代码文件（语言为 `bash`/`c`/`cpp`/`python`/`latex`/`plain`，读文件方式不需要 `[fragile]`）。图片和表格可以用 `\begin{Figure}*[小标题]` 与 `\begin{Table}[小标题]`（含 tblr）居中排版并附灰色小标题。页尾提供三格信息栏：`\VSPsetupfootline{课程与节次}{年份}{主讲者}`，无背景图的主题变体逐页展示并在尾页底部同步展示，shtu变体因背景图占据页底而仅在尾页底部展示。通过仓库 Makefile 构建时会自动配置 `TEXINPUTS`，文稿中不需要硬编码主题绝对路径。

代码块使用 `lstlisting`（放在 `[fragile]` frame 中），主题提供统一的 `vsp` 代码样式（浅色底、主题色框线、行号），不要使用原始 `verbatim`。

## License

项目源代码和原创文档使用 [MIT License](LICENSE)。ShanghaiTech 标识、Nailong 图像和 practice 中引用的论文/课程图片不由 MIT 重新授权，具体边界见 [THIRD_PARTY_ASSETS.md](THIRD_PARTY_ASSETS.md)。
