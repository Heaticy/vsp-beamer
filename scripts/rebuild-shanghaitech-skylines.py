#!/usr/bin/env python3
"""Derive the skyline backgrounds of classic-shtu from shanghaitech-master.pdf.

The classic-shtu theme draws its own title band with the white lockup, so its
content pages need the campus skyline and motto without the top-right crest,
in ShanghaiTech red and in each school color. Each output keeps the
1440x810 master page, so it overlays the slide exactly like the master.
Requires poppler (pdftocairo) and CairoSVG; everything stays vector.
"""
from pathlib import Path
import re
import subprocess
import tempfile

import cairosvg

ROOT = Path(__file__).resolve().parents[1]
BACKGROUNDS = ROOT / 'shared-assets/backgrounds'
# ShanghaiTech red and the school colors of the official slide template color scheme.
COLORS = {
    'red': '#A40006',     # ShanghaiTech
    'blue': '#004098',    # School of Information Science and Technology
    'green': '#009944',   # School of Physical Science and Technology
    'orange': '#F39800',  # School of Life Science and Technology
    'purple': '#7E3C93',  # School of Entrepreneurship and Management
    'cyan': '#269BC1',    # School of Creativity and Art
}
PATH = re.compile(r'<path [^>]*?d="M [\d.]+ ([\d.]+)[^>]*/>')
FILL = re.compile(r'fill="rgb\([^)]*\)"')


def main():
    with tempfile.TemporaryDirectory() as work:
        svg = Path(work) / 'master.svg'
        subprocess.run(['pdftocairo', '-svg', str(BACKGROUNDS / 'shanghaitech-master.pdf'),
                        str(svg)], check=True)
        source = svg.read_text()
    head = source[:source.index('<path')]
    # The crest and wordmark sit in the top band; skyline and motto start below mid-page.
    paths = [m.group(0) for m in PATH.finditer(source) if float(m.group(1)) > 405]
    for name, color in COLORS.items():
        body = ''.join(FILL.sub(f'fill="{color}"', p) for p in paths)
        target = BACKGROUNDS / f'shanghaitech-skyline-{name}.pdf'
        cairosvg.svg2pdf(bytestring=(head + body + '</svg>').encode(), write_to=str(target))
        print(f'{target.name}: {len(paths)} paths, {target.stat().st_size} bytes')


if __name__ == '__main__':
    main()
