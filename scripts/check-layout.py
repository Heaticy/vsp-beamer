"""Compare rendered pages, excluding PDF metadata. Never refresh baselines in CI."""

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / 'tests/layout.json'
THEMES = ('tutorial-red-shtu', 'tutorial-tech-dark', 'tutorial-tech-light')


def fingerprint(pdf):
    # Each page element includes line boundaries, font names/sizes and every
    # character's origin and quad. The outer document contains the input path.
    cmd = ['mutool', 'draw', '-q']
    tree = ET.fromstring(subprocess.check_output([*cmd, '-F', 'stext', '-o', '-', pdf]))
    pages = tree.findall('page')
    if not pages or not tree.findall('.//char'):
        raise ValueError(f'{pdf}: no extractable text')
    result = []
    with tempfile.TemporaryDirectory() as tmp:
        # Raw RGB catches changes to paths, artwork and glyph outlines too.
        subprocess.run([*cmd, '-r', '144', '-F', 'ppm', '-o', Path(tmp) / '%d.ppm', pdf], check=True)
        for number, page in enumerate(pages, 1):
            pixels = (Path(tmp) / f'{number}.ppm').read_bytes()
            result.append({
                'layout': hashlib.sha256(ET.tostring(page)).hexdigest(),
                'rgb144': hashlib.sha256(pixels).hexdigest(),
            })
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capture', type=Path, metavar='REFERENCE_DIR',
                        help='print baseline JSON from known-good template PDFs to stdout')
    args = parser.parse_args()
    directory = args.capture or ROOT / 'build/templates'
    actual = {name: fingerprint(directory / f'{name}.pdf') for name in THEMES}
    if args.capture:
        print(json.dumps(actual, indent=2))
        return 0

    expected = json.loads(BASELINE.read_text())
    failed = False
    for name, pages in actual.items():
        ref = expected[name]
        if len(ref) != len(pages):
            print(f'{name}: expected {len(ref)} pages, found {len(pages)}', file=sys.stderr)
            failed = True
        for number, (old, new) in enumerate(zip(ref, pages), 1):
            if old != new:
                changed = ', '.join(key for key in new if old.get(key) != new[key])
                print(f'{name}: page {number}: {changed} changed', file=sys.stderr)
                failed = True
        if ref == pages:
            print(f'[layout] {name}: {len(pages)} pages unchanged')
    return int(failed)


if __name__ == '__main__':
    sys.exit(main())
