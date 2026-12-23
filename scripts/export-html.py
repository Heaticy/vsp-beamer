"""Export a Beamer TeX source or PDF as an offline SVG presentation."""

import argparse
import concurrent.futures
from contextlib import ExitStack
import hashlib
import html.parser
import itertools
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from urllib.parse import parse_qsl, quote, unquote, urlsplit
import zipfile
import zlib

from deck import compile_tex

HERE = Path(__file__).resolve().parent
TRANSITIONS = ('fade', 'slide', 'none')
MARKER = '.vsp-beamer-export'

# Use MuPDF's PDF string decoder, page label number tree and coordinate
# transform (including inherited page boxes), not a regex over PDF syntax.
INSPECT = '''
var doc = new PDFDocument(scriptArgs[0]);
var count = doc.countPages();
function inspect(page) {
    var links = [], text = [], box, chars;
    page.getLinks().forEach(function(link) {
        var uri = link.getURI();
        if (uri.charAt(0) === '#') {
            var target = doc.resolveLink(uri);
            if (!(target >= 0 && target < count)) return;
            uri = '#' + (target + 1);
        }
        links.push([uri, link.getBounds()]);
    });
    page.toStructuredText().walk({
        beginLine: function(bounds) { box = bounds; chars = []; },
        onChar: function(ch) { chars.push(ch); },
        endLine: function() { text.push([chars.join(''), box]); }
    });
    print(JSON.stringify({frame: page.getLabel(), bounds: page.getBounds(), links: links, text: text}));
}
for (var i = 0; i < count; i++) {
    inspect(doc.loadPage(i));
    gc();
}
'''


class References(html.parser.HTMLParser):
    """Follow declared local resources, not arbitrary files beside a document."""

    def __init__(self):
        super().__init__()
        self.urls = set()

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if not value:
                continue
            if key in ('src', 'poster', 'data-src', 'data-poster', 'xlink:href') or (
                    key == 'href' and tag in ('link', 'use', 'image')) or (key == 'data' and tag == 'object'):
                self.urls.add(value)
            if key == 'srcset' and not value.startswith('data:'):
                self.urls.update(item.split()[0] for item in value.split(',') if item.strip())


def dependencies(path):
    if path.suffix.lower() not in ('.html', '.htm', '.css', '.svg'):
        return
    text = path.read_text(encoding='utf-8')
    refs = References()
    if path.suffix.lower() != '.css':
        refs.feed(text)
    refs.urls.update(re.findall(r'''(?:url\(\s*|@import\s+)["']?([^"')\s]+)''', text))
    for url in refs.urls:
        parts = urlsplit(url)
        if parts.path and not parts.scheme and not parts.netloc:
            if parts.path.startswith('/'):
                raise ValueError(f'{path}: use a relative asset URL: {url}')
            yield unquote(parts.path)


class Media:
    def __init__(self, out):
        self.root_ids = {}
        self.out = out
        self.copied = {}

    def set_roots(self, roots):
        # Search each PDF's own directories but keep stable destination names
        # across both variants, even for two different files named media/x.mp4.
        self.roots = {}
        for root in roots:
            root = root.resolve()
            self.roots[root] = self.root_ids.setdefault(root, len(self.root_ids))

    def copy(self, source, dest):
        if dest in self.copied:
            if self.copied[dest] != source:
                raise ValueError(f'media collision: {source} and {self.copied[dest]}')
            return
        self.copied[dest] = source
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dest)
        for url in dependencies(source):
            child = (source.parent / url).resolve()
            target = (dest.parent / url).resolve()
            if self.out not in target.parents or not any(root in child.parents for root in self.roots):
                raise ValueError(f'{source}: asset outside media roots: {url}')
            self.copy(child, target)

    def add(self, name):
        for root, i in self.roots.items():
            path = (root / name).resolve()
            if path.is_dir():
                path = (path / 'index.html').resolve()
            if path.is_file() and root in path.parents:
                relative = path.relative_to(root)
                # Preserve media/clip.mp4 while distinguishing it from clip.mp4
                # and resources under other search roots. Reserve root-N/ for these.
                if (not i and relative.parts[0] == 'media' and len(relative.parts) > 1
                        and not re.fullmatch(r'root-\d+', relative.parts[1])):
                    relative = relative.relative_to('media')
                else:
                    relative = Path(f'root-{i}') / relative
                self.copy(path, self.out / relative)
                return 'media/' + quote(relative.as_posix())
        raise ValueError(f'media not found under input directory, --base-dir or cwd: {name}')


def allowed_link(uri):
    if re.fullmatch(r'#[1-9][0-9]*', uri):
        return True  # Already resolved and range-checked by MuPDF.
    if re.search(r'[\s\\\x00-\x1f\x7f-\x9f]', uri):
        return False
    try:
        parts = urlsplit(uri)
    except ValueError:
        return False
    if parts.scheme in ('http', 'https'):
        return bool(parts.hostname)
    return parts.scheme == 'mailto' and not parts.netloc and bool(parts.path)


def page_data(raw, media):
    x, y, right, bottom = raw['bounds']
    w, h = right - x, bottom - y
    if w <= 0 or h <= 0:
        raise ValueError(f'invalid page bounds: {raw["bounds"]}')

    def box(rect, clip=True):
        x0, y0, x1, y1 = rect
        if clip:
            x0, y0 = max(x, x0), max(y, y0)
            x1, y1 = min(right, x1), min(bottom, y1)
            if x1 <= x0 or y1 <= y0:
                return None
        return [round(n, 7) for n in ((x0-x)/w, (y0-y)/h, (x1-x0)/w, (y1-y0)/h)]

    page = dict(frame=raw['frame'], aspect=w / h, media=[], links=[], text=[])
    for text, rect in raw['text']:
        if text.strip() and (bounds := box(rect)):
            page['text'].append(dict(text=text, box=bounds))
    for uri, rect in raw['links']:
        if not uri.startswith('vspmedia:'):
            if allowed_link(uri) and (bounds := box(rect)):
                page['links'].append(dict(href=uri, box=bounds))
            continue
        _, kind, value = uri.split(':', 2)
        if kind == 'transition':
            if value not in TRANSITIONS:
                raise ValueError(f'invalid transition: {value}')
            page['transition'] = value
        elif kind in ('video', 'html'):
            name, _, query = value.partition('?')
            options = dict(parse_qsl(query.replace(',', '&')))
            page['media'].append(dict(kind=kind, src=media.add(unquote(name)),
                                      options=options, box=box(rect, clip=False)))
    return page


def inline_json(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(',', ':')).replace('<', r'\u003c')


def write_pages(index, pdf, script, media, folder, default):
    # Stream one JSON record per physical page. Only the current overlay group
    # needs to stay in memory to determine its transition and total step count.
    layout = []
    command = ['mutool', 'run', script, pdf]
    with subprocess.Popen(command, stdout=subprocess.PIPE, encoding='utf-8') as process:
        pages = (page_data(json.loads(line), media) for line in process.stdout)
        for frame, group in itertools.groupby(pages, key=lambda p: p['frame']):
            steps = list(group)
            transition = next((p['transition'] for p in steps if 'transition' in p), default)
            for step, page in enumerate(steps, 1):
                if layout:
                    index.write(',')
                layout.append((frame, step, len(steps), page['aspect']))
                page.update(svg=f'{folder}/{len(layout)}.svg', step=step,
                            totalSteps=len(steps), transition=transition)
                index.write(inline_json(page))
    if process.returncode:
        raise subprocess.CalledProcessError(process.returncode, command)
    if not layout:
        raise ValueError(f'PDF contains no slides: {pdf}')
    return layout


def check_light(dark, light):
    if len(dark) != len(light):
        raise ValueError(f'--light page count mismatch: expected {len(dark)}, got {len(light)}')
    for number, (a, b) in enumerate(zip(dark, light), 1):
        if a[:3] != b[:3]:
            raise ValueError(f'--light page label/step mismatch on page {number}: {a[:3]} vs {b[:3]}')
        if not math.isclose(a[3], b[3], rel_tol=1e-6):
            raise ValueError(f'--light aspect ratio mismatch on page {number}: {a[3]} vs {b[3]}')


def deck_files(folder):
    # Do not silently skip inaccessible directories or follow symlinks when
    # deciding whether an existing tree belongs entirely to the exporter.
    paths = sorted(folder.iterdir())
    if not paths:
        raise ValueError(f'unmanaged empty export directory: {folder}')
    for path in paths:
        if path.is_symlink() or '\\' in path.name:
            raise ValueError(f'unsupported export path: {path}')
        if path.is_dir():
            yield from deck_files(path)
        elif path.is_file():
            yield path
        else:
            raise ValueError(f'unmanaged export entry: {path}')


def crc(path):
    value = 0
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            value = zlib.crc32(block, value)
    return value


def stamp(entries):
    digest = hashlib.sha256()
    for name, checksum in entries:
        digest.update(f'{name}\0{checksum}\0'.encode())
    return b'vsp-beamer html ' + digest.hexdigest().encode()


def zip_stamp(archive):
    return stamp((entry.filename, entry.CRC) for entry in archive.infolist())


def deck_stamp(folder):
    return stamp(('web/' + path.relative_to(folder).as_posix(), crc(path))
                 for path in deck_files(folder) if path != folder / MARKER)


def check_targets(out, bundle):
    if out.is_symlink() or (out.exists() and not out.is_dir()):
        raise ValueError(f'expected a dedicated output directory: {out}')
    if out.exists() and any(out.iterdir()):
        marker = out / MARKER
        if (marker.is_symlink() or not marker.is_file() or marker.read_bytes() != deck_stamp(out)):
            raise ValueError(f'unmanaged or modified output; choose a new --output directory: {out}')
    if bundle and (bundle.is_symlink() or bundle.exists()):
        if not bundle.is_symlink() and bundle.is_file() and zipfile.is_zipfile(bundle):
            with zipfile.ZipFile(bundle) as archive:
                if archive.comment == zip_stamp(archive):
                    return
        raise ValueError(f'refusing to replace an unmanaged ZIP: {bundle}')


def write_bundle(folder, bundle):
    with zipfile.ZipFile(bundle, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for path in deck_files(folder):
            name = 'web/' + path.relative_to(folder).as_posix()
            # Already compressed videos and images need no second encode.
            stored = path.suffix.lower() in ('.mp4', '.webm', '.png', '.jpg', '.jpeg', '.webp')
            archive.write(path, name, compress_type=zipfile.ZIP_STORED if stored else None)
        # Reuse the CRCs just computed by ZipFile instead of rereading the media.
        archive.comment = zip_stamp(archive)
        return archive.comment


def render_deck(args, src, light, tmp, out):
    tex = src.suffix.lower() == '.tex'
    if not tex and src.suffix.lower() != '.pdf':
        raise ValueError('expected a .tex or .pdf input')
    for tool in ('mutool', 'pdftocairo'):
        if not shutil.which(tool):
            raise ValueError(f'{tool} is required (install mupdf-tools and poppler-utils)')
    pdf = compile_tex(src, tmp) if tex else src
    variants = [('pages', pdf, 'pages')]
    if light:
        variants.append(('lightPages', light, 'pages-light'))
    media = Media(out / 'media')
    script = tmp / 'inspect.js'
    script.write_text(INSPECT, encoding='utf-8')
    template = (HERE / 'web-player.html').read_text(encoding='utf-8')
    before, after = template.split('__VSP_DECK__')
    out.mkdir()
    with (out / 'index.html').open('w', encoding='utf-8') as index:
        index.write(before + '{"title":' + inline_json(args.title or src.stem))
        for key, variant, folder in variants:
            roots = [src.parent] if key == 'pages' and tex else []
            source_dir = args.light_base_dir if key == 'lightPages' else args.source_dir
            if source_dir:
                roots.append(source_dir)
            media.set_roots([*roots, *args.base_dir, variant.parent, Path.cwd()])
            index.write(f',"{key}":[')
            layout = write_pages(index, variant, script, media, folder, args.transition)
            if key == 'pages':
                dark = layout
            else:
                check_light(dark, layout)
            index.write(']')
            (out / folder).mkdir()
        index.write('}' + after)

    def render(job):
        variant, folder, number = job
        subprocess.run(['pdftocairo', '-svg', '-f', str(number), '-l', str(number),
                        variant, out / folder / f'{number}.svg'], check=True)

    jobs = ((variant, folder, number) for _, variant, folder in variants for number in range(1, len(dark) + 1))
    with concurrent.futures.ThreadPoolExecutor() as pool:
        for _ in pool.map(render, jobs):
            pass
    return media.copied.values()


def target(path):
    if path.is_symlink():
        raise ValueError(f'refusing to replace a symlink: {path}')
    return path.resolve()


def export(args, tmp):
    src = args.input.resolve(strict=True)
    light = args.light.resolve(strict=True) if args.light else None
    if light and light.suffix.lower() != '.pdf':
        raise ValueError('expected a .pdf input for --light')
    out = target(args.output or Path('build/html') / src.stem)
    bundle = target(args.zip) if args.zip else None
    cwd = Path.cwd()
    if out == cwd or out in cwd.parents or out in src.parents or (light and out in light.parents):
        raise ValueError(f'choose a dedicated output directory that does not contain the input or cwd: {out}')
    if bundle and (bundle in (src, light, out) or out in bundle.parents or bundle in out.parents):
        raise ValueError('choose a separate --zip path outside the output directory')

    # Stage each artifact on its destination filesystem. The directory can be
    # rolled back until the final atomic ZIP replacement succeeds.
    with ExitStack() as stack:
        out.parent.mkdir(parents=True, exist_ok=True)
        work = Path(stack.enter_context(tempfile.TemporaryDirectory(dir=out.parent)))
        fresh, previous = work / 'web', work / 'previous'
        sources = render_deck(args, src, light, tmp, fresh)
        if any(path == bundle or out in path.parents for path in sources):
            raise ValueError('output directory or ZIP conflicts with source media')
        if bundle:
            bundle.parent.mkdir(parents=True, exist_ok=True)
            staged = Path(stack.enter_context(tempfile.TemporaryDirectory(dir=bundle.parent))) / 'web.zip'
            signature = write_bundle(fresh, staged)
        else:
            signature = deck_stamp(fresh)
        (fresh / MARKER).write_bytes(signature)
        check_targets(out, bundle)
        try:
            if out.exists():
                out.replace(previous)
            fresh.replace(out)
            if bundle:
                staged.replace(bundle)
        except BaseException:
            if not fresh.exists():
                out.replace(fresh)
            if previous.exists():
                previous.replace(out)
            raise
    print(out / 'index.html')
    if bundle:
        print(bundle)


def main():
    parser = argparse.ArgumentParser(prog='vsp-beamer html', description=__doc__)
    parser.add_argument('input', type=Path, metavar='INPUT.tex|INPUT.pdf')
    parser.add_argument('--output', type=Path, metavar='DIR',
                        help='new, empty or unmodified export directory (default: build/html/<stem>)')
    parser.add_argument('--zip', type=Path, metavar='PATH',
                        help='also write web/index.html and its assets to a ZIP outside DIR')
    parser.add_argument('--light', type=Path, metavar='SECOND.pdf',
                        help='matching light PDF for a dark/light presentation')
    parser.add_argument('--base-dir', type=Path, action='append', default=[], metavar='DIR',
                        help='additional media directory (repeatable, searched in argument order)')
    parser.add_argument('--source-dir', type=Path, help='primary source directory for precompiled PDF media')
    parser.add_argument('--light-base-dir', type=Path, help='source directory for light PDF media')
    parser.add_argument('--transition', choices=TRANSITIONS, default='fade')
    parser.add_argument('--title', help='browser tab title')
    args = parser.parse_args()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            export(args, Path(tmp))
    except (OSError, ValueError, subprocess.CalledProcessError, zipfile.BadZipFile) as error:
        parser.exit(1, f'{parser.prog}: {error}\n')


if __name__ == '__main__':
    main()
