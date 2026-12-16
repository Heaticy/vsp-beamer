"""Export a Beamer TeX source or PDF as an offline SVG presentation."""

import argparse
import concurrent.futures
from contextlib import ExitStack
import hashlib
import html.parser
import itertools
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from urllib.parse import parse_qsl, quote, unquote, urlsplit
import zipfile
import zlib

HERE = Path(__file__).resolve().parent
TRANSITIONS = ('fade', 'slide', 'none')
MARKER = '.vsp-beamer-export'

# Use MuPDF's PDF string decoder, page label number tree and coordinate
# transform (including inherited page boxes), not a regex over PDF syntax.
INSPECT = '''
var doc = new PDFDocument(scriptArgs[0]);
for (var i = 0; i < doc.countPages(); i++) {
    var page = doc.loadPage(i), links = [];
    page.getLinks().forEach(function(link) {
        var uri = link.getURI();
        if (uri.indexOf('vspmedia:') === 0)
            links.push([uri, link.getBounds()]);
    });
    print(JSON.stringify({frame: page.getLabel(), bounds: page.getBounds(), links: links}));
}
'''


def compile_tex(source, tmp):
    # Checkout, user installation and unpacked TDS archive respectively.
    if HERE.name == 'scripts':
        paths = [HERE.parent / 'themes', HERE.parent / 'shared-assets']
    else:
        paths = [HERE.parents[1] / 'tex']
    inputs = [f'{path}//' for path in paths] + [str(Path.cwd()), os.getenv('TEXINPUTS', ''), '']
    subprocess.run(['latexmk', '-xelatex', '-interaction=nonstopmode', '-halt-on-error',
                    '-file-line-error', f'-outdir={tmp}', source], cwd=source.parent,
                   env=dict(os.environ, TEXINPUTS=os.pathsep.join(inputs)), check=True)
    return tmp / source.with_suffix('.pdf').name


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
    def __init__(self, roots, out):
        self.roots = list(dict.fromkeys(p.resolve() for p in roots if p))
        self.out = out
        self.copied = {}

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
        for i, root in enumerate(self.roots):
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


def inspect_pdf(pdf, tmp, media, default):
    script = tmp / 'inspect.js'
    script.write_text(INSPECT)
    result = subprocess.check_output(['mutool', 'run', script, pdf], encoding='utf-8')
    pages = [json.loads(line) for line in result.splitlines()]
    if not pages:
        raise ValueError('PDF contains no slides')
    for number, page in enumerate(pages, 1):
        x, y, right, bottom = page.pop('bounds')
        w, h = right - x, bottom - y
        page.update(svg=f'pages/{number}.svg', aspect=w / h, media=[])
        for uri, (x0, y0, x1, y1) in page.pop('links'):
            _, kind, value = uri.split(':', 2)
            if kind == 'transition':
                if value not in TRANSITIONS:
                    raise ValueError(f'invalid transition: {value}')
                page['transition'] = value
            elif kind in ('video', 'html'):
                name, _, query = value.partition('?')
                options = dict(parse_qsl(query.replace(',', '&')))
                box = [(x0-x)/w, (y0-y)/h, (x1-x0)/w, (y1-y0)/h]
                page['media'].append(dict(kind=kind, src=media.add(unquote(name)),
                                          options=options, box=[round(n, 7) for n in box]))
    for _, group in itertools.groupby(pages, key=lambda p: p['frame']):
        steps = list(group)
        transition = next((p['transition'] for p in steps if 'transition' in p), default)
        for step, page in enumerate(steps, 1):
            page.update(step=step, totalSteps=len(steps), transition=transition)
    return pages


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


def render_deck(args, src, tmp, out):
    tex = src.suffix.lower() == '.tex'
    if not tex and src.suffix.lower() != '.pdf':
        raise ValueError('expected a .tex or .pdf input')
    for tool in ['mutool', 'pdftocairo'] + (['latexmk', 'xelatex'] if tex else []):
        if not shutil.which(tool):
            raise ValueError(f'{tool} is required (install mupdf-tools, poppler-utils; latexmk and texlive-xetex for TeX)')
    pdf = compile_tex(src, tmp) if tex else src
    roots = [src.parent if tex else None, args.base_dir, pdf.parent, Path.cwd()]
    media = Media(roots, out / 'media')
    pages = inspect_pdf(pdf, tmp, media, args.transition)
    (out / 'pages').mkdir(parents=True)

    def render(number):
        subprocess.run(['pdftocairo', '-svg', '-f', str(number), '-l', str(number),
                        pdf, out / pages[number - 1]['svg']], check=True)

    with concurrent.futures.ThreadPoolExecutor() as pool:
        for _ in pool.map(render, range(1, len(pages) + 1)):
            pass
    template = (HERE / 'web-player.html').read_text(encoding='utf-8')
    manifest = json.dumps(dict(title=args.title or src.stem, pages=pages)).replace('<', r'\u003c')
    (out / 'index.html').write_text(template.replace('__VSP_DECK__', manifest), encoding='utf-8')
    return media.copied.values()


def target(path):
    if path.is_symlink():
        raise ValueError(f'refusing to replace a symlink: {path}')
    return path.resolve()


def export(args, tmp):
    src = args.input.resolve(strict=True)
    out = target(args.output or Path('build/html') / src.stem)
    bundle = target(args.zip) if args.zip else None
    cwd = Path.cwd()
    if out == cwd or out in cwd.parents or out in src.parents:
        raise ValueError(f'choose a dedicated output directory that does not contain the input or cwd: {out}')
    if bundle and (bundle == src or bundle == out or out in bundle.parents or bundle in out.parents):
        raise ValueError('choose a separate --zip path outside the output directory')

    # Stage each artifact on its destination filesystem. The directory can be
    # rolled back until the final atomic ZIP replacement succeeds.
    with ExitStack() as stack:
        out.parent.mkdir(parents=True, exist_ok=True)
        work = Path(stack.enter_context(tempfile.TemporaryDirectory(dir=out.parent)))
        fresh, previous = work / 'web', work / 'previous'
        sources = render_deck(args, src, tmp, fresh)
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
    parser.add_argument('--base-dir', type=Path, metavar='DIR', help='additional media directory')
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
