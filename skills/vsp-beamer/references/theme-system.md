# Theme System

Read this reference when changing `src/core/*.tex` (shared core) or a named theme entry.

## Ownership

- `src/core/*.tex`: single editing source for the shared core (colors, fonts, page templates, blocks, lists, code, and helper commands), assembled into the committed single-file `themes/beamerthemeVSP.sty` in the fixed order defined by `scripts/sync-sources.py`. Do not edit `themes/beamerthemeVSP.sty` directly; run `make sync-sources` explicitly after edits (`make check` and packaging fail on mismatch without overwriting).
- `themes/beamertheme<name>.sty`: thin option entry only (unchanged entry points).
- `themes/beamerthemepresentation.sty`: shared presentation layer over the base VSP red tutorial layout that switches the default palette to crest red `#A40006` with gold (overridable via `\providecolor`), replaces cover, section, frame-title, footline and end templates (crest, white wordmark, and the skyline/motto cut from `shanghaitech-master-white.pdf`), inherits the soft-header rounded card callouts/blocks with sans-serif body text, and owns the `\VSPstat`/`\VSPmark`/`\VSPchip`/`\VSPsteps`/`\VSPmeter` components.
- `themes/beamerthemepresentation-{blackred,bluepink,lightred}.sty`: thin palette entries; `blackred` uses the default deep-crimson/gold palette, while `bluepink` and `lightred` define the six `SHTU*` colors before requiring `beamerthemepresentation`. Add further presentation palettes the same way.
- `themes/beamerthemetutorial-tech.sty`: SI100B circuit layer over the base VSP red tutorial layout. It replaces background, cover, section, frame-title (PCB-trace band and shared vector logo from `shared-assets/logos/`), footline and end templates, keeps the shared Latin Modern / Noto Sans CJK SC typography and fixed tutorial title alignment, draws callouts/blocks as rounded cards with a soft-tinted header band, and owns its own `\VSPstat` and `VSPcard`. `beamerthemetutorial-tech-{dark,light}.sty` only set `\VSPtechvariant` before requiring it; the layer picks palette and `tech-<variant>-*.pdf` art from that macro.
- `themes/beamerthemeclassic-shtu.sty`: both the `classic-shtu` entry and its layout layer over `beamerthemeVSP`. It owns the background, cover, section, frame-title, footline and end templates. Content pages have one layout, the official diagonal band (solid triangle with white lockup, light tinted band, right-aligned white title, same-color skyline `shanghaitech-skyline-<color>.pdf`). Theme options set the initial color; `\VSPclassiccolor{<color>}` changes the color for subsequent content pages. The cover, section and end pages always use the official red gradient.
- `templates/*.tex`: concise editable examples (no theme implementation) and the source for `skills/vsp-beamer/references/templates/*.tex` snapshots, synced explicitly via `make sync-sources`.
- `practice/**/*.tex`: content-heavy examples with local assets.

## Fixed typography

The shared font scale is mapped from the VSP-Marp 1280x720 design tokens and should remain centralized:

| Role | Beamer size / leading |
| --- | --- |
| Body | 8.86 / 12.85 pt (`25px`) |
| Display / cover / end title | 19.49 / 23.38 pt (`55px`) |
| Subtitle | 14.88 / 17.85 pt (`42px`) |
| Heading / frame title | 13.47 / 16.16 pt (`38px`) |
| Subheading | 10.63 / 12.76 pt (`30px`) |
| Section transition | 35.43 / 42.52 pt (`100px`, Marp `section.trans h2` = `4rem`) |
| Footer | 7.8 / 9.45 pt (`22px`) |
| Page number | 4.25 / 5.1 pt (`12px`) |
| Code preset (`\vspcodefont`) | 7.09 / 8.51 pt (`20px`) |

Note: the `vsp` listings style still carries `\vspcodefont`, but the theme applies minimus-code's `\lstset` on top of it (same stacking as liyuxuan3003's CS100Linux build), so code actually renders at the current frame font size with blue bold keywords, red comments, magenta strings, tiny line numbers, and fixed 0.5em columns; only background, rule color, frame spacing, and number sep stay VSP-flavored.

- Keep body, cover, frame-title, section, footer, page-number, and code sizes on the named VSP-Marp preset commands in `src/core/*.tex` (assembled into `themes/beamerthemeVSP.sty`); do not add local `\small` or arbitrary `\fontsize` patches.
- Marp emphasis parity: `\alert` colors in `VSPAccent` and bolds (Marp `strong`; `alerted text` is `VSPAccent` with `series=\bfseries`), while `\textbf` keeps its standard meaning. Beamer's own titles, labels, and block headers use font templates, not `\alert`, so they are unaffected.
- `\parskip` is 6pt with zero `\parindent`, so consecutive paragraphs are visually separated.
- minimus-code parity: inline code is `\code{...}` (an `\lstinline` wrapper with phantom-math CJK padding; braces only, escape `%` and `\` as `\%`/`\\`). External code files go in `\begin{Code}*[language] \lstinputlisting{...} \end{Code}`, where the language is one of the lst styles `bash`, `c`, `cpp`, `python`, `latex`, `plain` (identifiers paint dark green for the programming languages). Reading from files does not need `[fragile]`; inline `lstlisting` blocks still do. `\begin{Figure}*[caption]` and `\begin{Table}[caption]` center content with a small muted caption (below/above) and never float; `tblr` tables are supported via tabularray.

## Section transition pages

Match VSP-Marp's `trans` contract:

- Red, purple, tutorial, and SHTU transitions use a full `VSPPrimary` canvas with centered white `section title` text.
- SHTU transition pages deliberately suppress the ShanghaiTech master background, just as Marp excludes `.trans` from that background selector.
- Nailong transitions use `shared-assets/nailong/nailong-bg.pdf` over white at 45% opacity, with centered white text and a restrained dark shadow.
- Do not draw an underline or decorative horizontal rule below the centered section title.
- Keep the title at the fixed 22.68/27.22pt `section` preset, which maps Marp's 64px heading through the 1280px-to-453.543pt page scale.

## Emphasis callouts

All themes render callouts (`vspcallout` / `vspquote*`) and Beamer `block` environments as rounded cards with a subtle border, a soft-tinted header band with bold colored title text, and a clean body area (no vertical accent bars or cross-color gradients).

| Marp class | Beamer environment | Accent color |
| --- | --- | --- |
| `bq` | `vspquote` | preset-aware `VSPCalloutDefault` |
| `bq-blue` | `vspquoteblue` | `VSPCalloutBlue` |
| `bq-red` | `vspquotered` | `VSPCalloutRed` |
| `bq-green` | `vspquotegreen` | `VSPCalloutGreen` |
| `bq-purple` | `vspquotepurple` | `VSPCalloutPurple` |
| `bq-black` | `vspquoteblack` | `VSPCalloutBlack` |
| `bq-yellow` | `vspquoteyellow` | `VSPCalloutYellow` |

The default accent follows the active theme (`VSPCalloutRed` for red tutorials, `VSPPrimary` for purple/report, `VSPAmberCallout` for Nailong, `SHTURed` for `presentation-*`, and `TechAccent` for `tech-*`). Variant environments always use the explicitly named color.

Pass the callout title as the required environment argument, then place the body inside:

```tex
\begin{vspquote}{强调引用}
适合突出课堂提示、注意事项或阶段性结论。
\end{vspquote}
```

Do not use the plain `quote` environment for an emphasis callout. On a callout-only example slide, use a top-aligned frame such as `\begin{frame}[t]{...}` so the box occupies Marp's content start rather than Beamer's default vertical center.

## Cover and end pages

Set presenter metadata through the shared speaker API:

```tex
\VSPsetspeaker{Presenter Name}{name@example.com}
\VSPsetspeaker[主讲人]{Presenter Name}{School or team}
```

The optional argument controls the pill label and defaults to `Speaker`. The command also updates Beamer's standard `\author` and `\institute` metadata, so existing PDF metadata and third-party Beamer tooling continue to work. Plain `\author`/`\institute` remain compatible, but use `\VSPsetspeaker` in VSP templates so the label, name, and detail line stay one component.

Fill the three-slot footline with the course metadata API:

```tex
\VSPsetupfootline{CS100 Recitation 1}{Fall 2026}{Presenter Name}
```

- The three slots are left course and session, middle term, right speaker; they default to empty, so decks opt in per use.
- On plain-canvas variants the footline renders the row on every page; the end frame repeats the same row at the bottom in both variants.
- On SHTU (or any variant whose background image occupies the bottom corners) the row would be occluded: the footline keeps the centered compact page number, and the course row renders only on the end frame.

- `tutorial-red-shtu` follows Marp `cover_e`: diagonal white/primary cover field, top-left ShanghaiTech mark, left content column, and bottom-right white university wordmark.
- Its `\VSPendframe` follows Marp `lastpage`: white canvas, primary horizontal band, centered white display title, and bottom metadata.
- Do not substitute the generic white-background title layout for SHTU.

## SHTU background layering

`tutorial-red-shtu` and `report-red-shtu` use `shared-assets/backgrounds/shanghaitech-master.pdf` (vector trace of the 8K PNG master) as a full-page background. `report-red-shtu` places the report's centered title block over that SHTU background.

- Keep `normal text` and `frametitle` backgrounds transparent for SHTU.
- Keep non-SHTU themes on their existing opaque white canvas.
- SHTU end pages and the tutorial cover own their Marp-matched full-page fills; the report cover and ordinary body pages keep the transparent background layering.
- Stop frame-title rules before the right-top university name.
- Keep the footline away from the skyline and motto; a centered compact page number is appropriate, and the `\VSPsetupfootline` row belongs on the end frame only.
- Place body content in the large central white area instead of adding a second opaque panel.

## Change isolation

A shared edit must preserve all thirteen theme entries, single-file `themes/beamerthemeVSP.sty` distribution, and layout baselines. Put base SHTU-specific behavior inside `\ifvsp@shtu`, Nailong-specific behavior inside `\ifvsp@nailong`, and report/tutorial differences inside the existing report conditional. After editing `src/core/*.tex` or `templates/*.tex`, run `make sync-sources`, then run `make check`.
