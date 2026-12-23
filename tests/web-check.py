"""Check the offline WebMotion export against the built PDF and sample assets."""

import json
import re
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
    deck = None

    def handle_starttag(self, tag, attrs):
        if tag == 'script' and dict(attrs).get('id') == 'deck':
            self.in_deck = True

    def handle_data(self, data):
        if self.in_deck:
            self.deck = json.loads(data)
            self.in_deck = False


def check(bundle, output):
    index = bundle.read('web/index.html')
    if index != (output / 'index.html').read_bytes():
        raise ValueError('ZIP and output directory have different players')
    player = Player()
    player.feed(index.decode('utf-8'))
    player.close()
    count = int(subprocess.check_output(['mutool', 'show', PDF, 'trailer/Root/Pages/Count']))
    if not player.deck or not player.deck.get('title'):
        raise ValueError('missing deck or title')
    dark, light = player.deck['pages'], player.deck['lightPages']
    for pages, folder in ((dark, 'pages'), (light, 'pages-light')):
        if len(pages) != count:
            raise ValueError(f'expected {count} PDF pages in {folder}')
        check_pages(bundle, pages, folder)
    for number, (a, b) in enumerate(zip(dark, light), 1):
        if any(a[key] != b[key] for key in ('frame', 'step', 'totalSteps', 'aspect', 'text', 'media')):
            raise ValueError(f'inconsistent variants on page {number}')
    links = {link['href'] for link in light[0]['links']}
    expected = {'#2', 'https://example.org/', 'http://example.org/x', 'mailto:team@example.org'}
    if missing := expected - links:
        raise ValueError(f'missing PDF links in light variant: {missing}')
    if any(link['href'] == 'https://example.org/' for link in dark[0]['links']):
        raise ValueError('light annotation leaked into dark variant')
    print(f'WebMotion: checked {count} pages in both variants, links, text and offline assets')


def check_box(item, number):
    x, y, w, h = item['box']
    if not (0 <= x < x + w <= 1.0000001 and 0 <= y < y + h <= 1.0000001):
        raise ValueError(f'invalid normalized box on page {number}: {item}')


def check_pages(bundle, pages, folder):
    title = ''.join(line['text'] for line in pages[0]['text'])
    if '滑窗动态高斯' not in ''.join(title.split()):
        raise ValueError('missing Chinese title text')

    expected = {
        'window-why.html': ('html', 'anim/window-why.html'),
        'window-overlap.html': ('html', 'anim/window-overlap.html'),
        'gaussian-motion.mp4': ('video', 'media/gaussian-motion.mp4'),
    }
    seen = set()
    overlap = []
    for number, page in enumerate(pages, 1):
        svg = page['svg']
        if svg != f'{folder}/{number}.svg':
            raise ValueError(f'wrong SVG reference for page {number}: {svg}')
        if ElementTree.fromstring(bundle.read('web/' + svg)).tag != '{http://www.w3.org/2000/svg}svg':
            raise ValueError(f'invalid SVG for page {number}: {svg}')
        for line in page['text']:
            check_box(line, number)
            if not line['text'].strip():
                raise ValueError(f'blank text on page {number}')
        for link in page['links']:
            check_box(link, number)
            href = link['href']
            if not (re.match(r'(?i)https?://|mailto:', href) or
                    (re.fullmatch(r'#[1-9][0-9]*', href) and int(href[1:]) <= len(pages))):
                raise ValueError(f'unsafe link on page {number}: {href}')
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


def main():
    with TemporaryDirectory() as tmp:
        output = Path(tmp) / 'web'
        archive = Path(tmp) / 'offline.zip'
        # Add real annotations to a separate PDF, never to the built sample.
        light = Path(tmp) / 'light.pdf'
        script = Path(tmp) / 'annotate.js'
        script.write_text('''
var doc = new PDFDocument(scriptArgs[0]), page = doc.loadPage(0);
['#page=2', 'https://example.org/', 'http://example.org/x', 'mailto:team@example.org',
 'javascript:alert(1)', 'data:text/plain,blocked', 'ftp://example.org/'].forEach(function(uri, i) {
    page.createLink([10, 10 + 15*i, 80, 20 + 15*i], uri);
});
doc.save(scriptArgs[1]);
''', encoding='utf-8')
        subprocess.run(['mutool', 'run', script, PDF, light], check=True)
        subprocess.run([ROOT / 'scripts/vsp-beamer', 'html', PDF, '--light', light,
                        '--base-dir', ROOT, '--base-dir', tmp,
                        '--output', output, '--zip', archive], cwd=tmp, check=True)
        with ZipFile(archive) as bundle:
            check(bundle, output)


if __name__ == '__main__':
    main()
