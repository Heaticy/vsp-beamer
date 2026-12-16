"""Check the offline WebMotion export against the built PDF and sample assets."""

import json
import subprocess
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import unquote
from xml.etree import ElementTree
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = Path('practice/Presentation-WebMotion')
PDF = ROOT / 'build' / SAMPLE / 'Presentation-WebMotion.pdf'


class Player(HTMLParser):
    in_deck = False
    pages = None

    def handle_starttag(self, tag, attrs):
        if tag == 'script' and dict(attrs).get('id') == 'deck':
            self.in_deck = True

    def handle_data(self, data):
        if self.in_deck:
            self.pages = json.loads(data)['pages']
            self.in_deck = False


def check(bundle, output):
    index = bundle.read('web/index.html')
    if index != (output / 'index.html').read_bytes():
        raise ValueError('ZIP and output directory have different players')
    player = Player()
    player.feed(index.decode('utf-8'))
    player.close()
    count = int(subprocess.check_output(['mutool', 'show', PDF, 'trailer/Root/Pages/Count']))
    if not player.pages or len(player.pages) != count:
        raise ValueError(f'expected a deck with {count} PDF pages')

    expected = {
        'window-why.html': ('html', 'anim/window-why.html'),
        'window-overlap.html': ('html', 'anim/window-overlap.html'),
        'gaussian-motion.mp4': ('video', 'media/gaussian-motion.mp4'),
    }
    seen = set()
    overlap = []
    for number, page in enumerate(player.pages, 1):
        svg = page['svg']
        if svg != f'pages/{number}.svg':
            raise ValueError(f'wrong SVG reference for page {number}: {svg}')
        if ElementTree.fromstring(bundle.read('web/' + svg)).tag != '{http://www.w3.org/2000/svg}svg':
            raise ValueError(f'invalid SVG for page {number}: {svg}')
        for item in page['media']:
            src = unquote(item['src'])
            path = Path(src)
            if not src.startswith('media/') or '..' in path.parts:
                raise ValueError(f'non-local media on page {number}: {src}')
            kind, source = expected[path.name]
            data = bundle.read('web/' + src)
            if item['kind'] != kind or not data or data != (ROOT / SAMPLE / source).read_bytes():
                raise ValueError(f'invalid {kind} on page {number}: {src}')
            seen.add(path.name)
            if path.name == 'window-overlap.html':
                overlap.append((page['step'], page['totalSteps']))
    if missing := expected.keys() - seen:
        raise ValueError(f'missing sample media: {sorted(missing)}')
    if overlap != [(1, 2), (2, 2)]:
        raise ValueError(f'expected both overlap animation steps, got {overlap}')
    print(f'WebMotion: checked {count} pages and {len(seen)} offline assets')


def main():
    with TemporaryDirectory() as tmp:
        output = Path(tmp) / 'web'
        archive = Path(tmp) / 'offline.zip'
        subprocess.run([ROOT / 'scripts/vsp-beamer', 'html', PDF, '--base-dir', ROOT,
                        '--output', output, '--zip', archive], cwd=tmp, check=True)
        with ZipFile(archive) as bundle:
            check(bundle, output)


if __name__ == '__main__':
    main()
