"""Export a Beamer TeX source or PDF as an offline SVG presentation."""

import argparse
import concurrent.futures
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

HERE = Path(__file__).resolve().parent
TRANSITIONS = ('fade', 'slide', 'none')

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
            if key in ('src', 'poster', 'xlink:href') or (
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
        if source != dest:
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
                path /= 'index.html'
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


def export(args, tmp):
    src = args.input.resolve(strict=True)
    out = (args.output or Path('build/html') / src.stem).resolve()
    tex = src.suffix.lower() == '.tex'
    if not tex and src.suffix.lower() != '.pdf':
        raise ValueError('expected a .tex or .pdf input')
    for tool in ['mutool', 'pdftocairo'] + (['latexmk', 'xelatex'] if tex else []):
        if not shutil.which(tool):
            raise ValueError(f'{tool} is required (install mupdf-tools, poppler-utils; latexmk and texlive-xetex for TeX)')
    pdf = compile_tex(src, tmp) if tex else src
    roots = [src.parent if tex else None, args.base_dir, pdf.parent, Path.cwd()]
    pages = inspect_pdf(pdf, tmp, Media(roots, out / 'media'), args.transition)
    (out / 'pages').mkdir(parents=True, exist_ok=True)

    def render(number):
        subprocess.run(['pdftocairo', '-svg', '-f', str(number), '-l', str(number),
                        pdf, out / pages[number - 1]['svg']], check=True)

    with concurrent.futures.ThreadPoolExecutor() as pool:
        for _ in pool.map(render, range(1, len(pages) + 1)):
            pass
    template = (HERE / 'web-player.html').read_text(encoding='utf-8')
    manifest = json.dumps(dict(title=args.title or src.stem, pages=pages)).replace('<', r'\u003c')
    (out / 'index.html').write_text(template.replace('__VSP_DECK__', manifest), encoding='utf-8')
    print(out / 'index.html')


def main():
    parser = argparse.ArgumentParser(prog='vsp-beamer html', description=__doc__)
    parser.add_argument('input', type=Path, metavar='INPUT.tex|INPUT.pdf')
    parser.add_argument('--output', type=Path, metavar='DIR', help='default: build/html/<stem>')
    parser.add_argument('--base-dir', type=Path, metavar='DIR', help='additional media directory')
    parser.add_argument('--transition', choices=TRANSITIONS, default='fade')
    parser.add_argument('--title', help='browser tab title')
    args = parser.parse_args()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            export(args, Path(tmp))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f'{parser.prog}: {error}\n')


if __name__ == '__main__':
    main()
