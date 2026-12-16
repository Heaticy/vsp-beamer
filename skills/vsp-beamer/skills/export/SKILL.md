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

## Offline web export

- Keep all typography and layout in XeLaTeX. Use `\VSPvideo[loop=1&autoplay=1&muted=1&controls=0]{media/clip.mp4}{fallback}` or `\VSPhtml[bg=white]{media/scene.html}{fallback}` with a static graphic or TikZ box of the same aspect ratio. `\VSPtransition{slide}` overrides the default fade; `none` disables frame motion.
- Run `make html INPUT=slides.tex [OUTPUT=directory] [ZIP=talk.zip]` or `vsp-beamer html slides.pdf --base-dir source --output show --zip talk.zip` (checkout: `./scripts/vsp-beamer`). Requires Python 3, MuPDF `mutool` 1.23+ and `pdftocairo`. `make check` automatically runs `make web-check` to verify the WebMotion offline bundle.
- Hand off the entire output directory or the zip archive (extract and open `web/index.html` offline; PDFs remain static). Check overlays, video continuity, `data-src`/`data-poster` media, poster fallback on video decode failure, retryable page turns, and CS280 click zones (left third back, rest forward, skipping interactive controls). HTML animations must play standalone and may listen for `vsp-slide-step` messages (`frame`, one-based `step`, `totalSteps`).

## Output

Report:

- editable source and asset paths
- final PDF paths and counts
- validation evidence
- ignored/removed generated directories
- remaining release actions such as commit or remote setup
