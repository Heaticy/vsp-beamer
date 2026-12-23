---
name: vsp-beamer-export
description: Prepare final VSP-Beamer deliverables and repository output for handoff, GitHub, GitLab, or release. Use when the user asks to export, package, organize final files, clean outputs, prepare a repository, or invokes vsp-beamer:export / vb:export.
---

# VSP-Beamer Export

Deliver editable sources and verified PDFs without committing transient build state.

## Inputs

- final `.tex` source and local assets
- final PDF or requested full `build/` tree
- audit/check evidence
- requested naming, destination, and release context

## Process

1. Confirm source and final PDF paths correspond.
2. Ensure `make check` has passed after the latest shared change.
3. Keep generated PDFs under `build/`; never recreate `dist/`.
4. Remove `.beamer-cache/`, `.vspi/`, temporary rasters, and obsolete output only when the user requests cleanup and verification is complete.
5. Keep `build/` ignored for source publication unless the user explicitly wants committed binaries.
6. For GitHub/GitLab, verify CI files, license, ignore rules, binary attributes, and individual file-size limits.
7. Do not commit, configure remotes, or push without explicit instruction and remote details.

## Offline web export and unified build

- Keep all typography and layout in XeLaTeX (`.tex` is the sole presentation source; JSON is optional CLI diagnostic output only). Use `\VSPvideo[loop=1&autoplay=1&muted=1&controls=0]{media/clip.mp4}{fallback}`, `\VSPhtml[bg=white]{media/scene.html}{fallback}`, or `\VSPwidget[bg=white]{media/scene.html}{.48\paperheight}[fallback]` (from `\usepackage{vsp-layouts}`) with a static graphic or TikZ box of the same aspect ratio. `\VSPtransition{slide}` overrides the default fade; `none` disables frame motion.
- Preferred unified CLI (`./scripts/vsp-beamer` in a checkout, or installed `vsp-beamer`):
  - `vsp-beamer build INPUT.tex|INPUT.pdf --all [--light SECOND.tex|SECOND.pdf] [--strict] [--json] [--output DIR] [--base-dir DIR]`: compiles each `.tex` once into `build/<stem>/` (`<stem>.pdf`, optional `<stem>-light.pdf`, `web/index.html`, and `<stem>_web.zip` whose ZIP entry is `web/index.html`). Paired `--light` decks must match pages and steps. `--json` emits `{ok, diagnostics, outputs}`; `--strict` blocks overflow, missing characters, and other `severity=error` findings before publishing.
  - `vsp-beamer html INPUT.tex|INPUT.pdf [--light SECOND.pdf] [--output DIR] [--zip PATH] [--base-dir DIR] [--transition fade|slide|none] [--title TEXT]` (or `make html INPUT=slides.tex [OUTPUT=directory] [ZIP=talk.zip] [LIGHT=light.pdf]`).
  - `vsp-beamer preview INPUT [--light SECOND] [--base-dir DIR] [--port N] [--watch]` serves a local loopback live-reload preview.
  - Runtime requirements remain Python 3 stdlib, MuPDF `mutool` 1.23+, and `pdftocairo` (zero new pip dependencies for users). `make check` runs `make web-check` and `make cli-check`; `make browser-check` is an optional developer-machine check requiring Python Playwright + Chromium.
- Hand off the entire output directory or the zip archive (extract and open `web/index.html` offline; PDFs remain static). Player capabilities include paired dark/light switching (`L` when `--light` is provided), selectable text overlay, `Ctrl+F` / `/` in-slide search, internal/external links, video continuity, `data-src`/`data-poster` media, poster fallback on video decode failure, retryable page turns, and CS280 click zones (left third back, rest forward, skipping links, selections, and interactive controls). Note that the transparent text/link overlay is positioned over SVG pages and is not equivalent to a full semantic HTML DOM.
- Interactive widgets may load `scripts/vsp-widget.js` (`share/web/vsp-widget.js` when installed; see `tests/widget.html`) inside `\VSPhtml` / `\VSPwidget` HTML to handle `postMessage` lifecycle messages `vsp-slide-enter`, `vsp-slide-leave`, `vsp-slide-theme`, and `vsp-slide-step` (`frame`, one-based `step`, `totalSteps`, `theme`). Animations and widgets must also work standalone when opened directly.

## Output

Report:

- editable source and asset paths
- final PDF paths and counts
- validation evidence
- ignored/removed generated directories
- remaining release actions such as commit or remote setup
