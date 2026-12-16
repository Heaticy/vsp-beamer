# Presentation-WebMotion

VSP-Beamer `v0.6.0` 的公开示例文稿，演示 **Beamer-first Web Motion** 工作流：

- 用标准 `\usetheme{presentation-bluepink}` + XeLaTeX 掌控全部中英文排版、公式和布局；
- 通过 `\VSPhtml`、`\VSPvideo`、`\VSPtransition` 在源稿中标注交互动画、循环视频与翻页过渡；
- 编译生成的 PDF 保留完整的静态矢量图与视频封面，导出 HTML 后可在浏览器离线全屏演示。

## 目录结构

```text
Presentation-WebMotion/
├── Presentation-WebMotion.tex   # 主讲稿（蓝粉主题，16:9）
├── anim/
│   ├── window-why.html          # 交互动画：为什么切 4 帧时间窗（三条路线对比）
│   └── window-overlap.html      # 交互动画：为什么要重叠 1 帧（O=0 跳变 vs O=1 对齐）
├── media/
│   ├── gaussian-motion.mp4      # 原创合成的 6s 循环 4D 高斯运动视频（H.264, yuv420p）
│   └── gaussian-motion.png      # PDF 静态回退封面帧
└── README.md
```

## 构建与导出

在仓库根目录执行：

```bash
# 编译 PDF（默认随 make build / make check 一起验证）
make render INPUT=practice/Presentation-WebMotion/Presentation-WebMotion.tex

# 导出独立可离线播放的交互网页
./scripts/vsp-beamer html \
  practice/Presentation-WebMotion/Presentation-WebMotion.tex \
  --output /tmp/vsp-webmotion-demo
```

`anim/window-why.html` 与 `anim/window-overlap.html` 均为零外部依赖的单文件 HTML，也可直接用浏览器双击打开独立预览或复用至课程/博客网页。
