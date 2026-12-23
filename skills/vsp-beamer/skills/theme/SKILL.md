---
name: vsp-beamer-theme
description: Select, explain, apply, or modify VSP-Beamer themes, palettes, typography, title/section/end pages, blocks, backgrounds, and footlines. Use when the user asks about theme, template, style, colors, fonts, SHTU branding, or invokes vsp-beamer:theme / vb:theme.
---

# VSP-Beamer Theme

Read `../../references/theme-system.md` before changing theme code.

## Theme selection

Prefer ShanghaiTech-branded themes:

- `report-red-shtu`: default for paper, project, progress, and formal technical reports
- `tutorial-red-shtu`: default for teaching and recitation
- `classic-shtu`: official ShanghaiTech PPT template look, with vector PDF branding and red gradient cover, section, and end pages. Content pages use the official diagonal title band, ShanghaiTech red by default; `\usetheme[blue]{classic-shtu}` changes the default color, and `\VSPclassiccolor{<color>}` between frames switches subsequent content pages. Available colors: `red`, `blue` (`sist`), `green` (`spst`), `orange` (`slst`), `purple` (`sem`), and `cyan` (`sca`).
- `presentation-blackred`: ShanghaiTech-branded presentation: black-red crimson gradient cover with crest, wordmark, motto and campus skyline; agenda section pages; progress footline; stat/step/meter components
- `presentation-bluepink`: presentation layout in blue and pink
- `presentation-lightred`: presentation layout in light coral red and dawn apricot
- `tutorial-tech-dark` / `tutorial-tech-light`: SI100B circuit look for technical teaching and talks: PCB-trace title band with the shared vector school logo, unified Latin Modern / Noto Sans CJK SC typography, rounded cards, stat/image cards; dark near-black-blue or light grey canvas

Unbranded themes are not recommended. Use them only when the user explicitly requests no ShanghaiTech branding:

- `report-red-no-shtu` and `tutorial-red-no-shtu`: unbranded red report and teaching styles
- `report-nailong`, `tutorial-nailong`, and `tutorial-purple`: unbranded alternate styles

## Process

1. Select a theme from audience, scenario, density, and branding needs.
2. Read the matching root template and thin theme entry.
3. Put reusable shared changes in `src/core/*.tex` (never edit `themes/beamerthemeVSP.sty` directly; `scripts/sync-sources.py` assembles it in fixed order) or in the layer that owns the design; keep named entries unchanged and documents semantic.
4. Keep the fixed typography scale centralized in named Beamer fonts.
5. Isolate SHTU behavior with `\ifvsp@shtu`; preserve its right-top name, left-bottom skyline, and right-bottom motto.
6. Preserve non-target theme behavior, single-file `beamerthemeVSP.sty` distribution, and layout baselines. Keep optional slide layout helpers in `themes/vsp-layouts.sty` (`\VSPtwoCols`, `\VSPthreeCols`, `\VSPgrid`, `\VSPimageText`, `\VSPwidget`; see `tests/layouts.tex`) rather than altering existing theme defaults.
7. After editing `src/core/*.tex` or `templates/*.tex`, run `make sync-sources` explicitly (`make check` and packaging fail on mismatch without overwriting). Render a representative deck, rasterize all pages, then run `make check` for shared changes.

## Output

Report theme choice/rationale or exact theme changes, affected pages/themes, visual evidence, and full check result.
