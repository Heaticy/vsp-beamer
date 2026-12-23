"""Audit PDF page geometry and ink, or parse XeLaTeX diagnostics for the build CLI."""

import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


_FILE_LINE = re.compile(r'(.+?):(\d+):\s*(.*)')
_NOTICE = re.compile(r'(LaTeX(?:3| Font)?|(?:Package|Class|Module) \S+) (Warning|(?:Fatal )?Error):')
_BOX = re.compile(r'(Overfull|Underfull) \\([hv]box)\b')
_INPUT_LINE = re.compile(r'\b(?:on input|at) lines? (\d+)(?:--(\d+))?')


def _log_kind(message, error):
    box = _BOX.match(message)
    if box:
        return (box[1].lower() + '-' + box[2], 'error' if box[1] == 'Overfull' else 'warning')
    if message.startswith('Missing character:'):
        return 'missing-character', 'error'
    notice = _NOTICE.match(message)
    if notice:
        origin, level = notice.groups()
        kind = 'font' if origin == 'LaTeX Font' else origin.split()[0].lower()
        if level.endswith('Error'):
            return kind + '-error', 'error'
        # Preserve the existing make check policy, including package warnings.
        severity = 'error' if kind in ('font', 'package') or origin == 'Class beamer' else 'warning'
        if 'undefined' in message.lower():
            for name in ('reference', 'citation'):
                if re.search(rf'\b{name}s?\b', message, re.I):
                    return 'undefined-' + name, severity
        return kind + '-warning', severity
    if error:
        return 'tex-error', 'error'
    if message.startswith(('Latexmk: Missing input file', 'Latexmk: Errors,', 'xdvipdfmx:fatal:')):
        return 'build-error', 'error'
    if message.startswith('xdvipdfmx:warning:'):
        return 'xdvipdfmx-warning', 'warning'
    return None


def log_diagnostics(log: str) -> list[dict]:
    """Return explicit source locations only; TeX shipout counters are not source pages."""
    lines = log.splitlines()
    diagnostics = []
    pending = None
    i = 0
    while i < len(lines):
        raw = lines[i]
        i += 1
        message = raw.strip()
        if pending is not None:
            context = re.match(r'l\.(\d+)\b', message)
            if context:
                pending['line'] = int(context[1])
                pending = None
                continue
        source = _FILE_LINE.fullmatch(message)
        if source:
            message = source[3]
        error = source is not None or message.startswith('!')
        message = message.lstrip('! ').strip()
        if not error and not message.startswith(('Overfull', 'Underfull', 'Missing character:',
                                                 'LaTeX', 'Package ', 'Class ', 'Module ',
                                                 'Latexmk:', 'xdvipdfmx:')):
            continue
        # TeX wraps at max_print_line, sometimes in the middle of a word. LaTeX
        # also uses labelled continuation lines, e.g. (Font) and (hyperref).
        notice = _NOTICE.match(message)
        if notice or error or _BOX.match(message) or message.startswith('Missing character:'):
            label = '(' + notice[1].split()[-1] + ')' if notice else None
            while i < len(lines) and lines[i].strip():
                following = lines[i]
                if label and following.startswith(label):
                    message += ' ' + following[len(label):].strip()
                elif re.match(r'\s*(?:on input|at) lines? \d+', following):
                    message += ' ' + following.strip()
                elif len(raw) in (77, 78, 79) and not re.match(
                        r'[!(\[\\]|l\.\d|(?:LaTeX|Package|Class|Missing character|Overfull|Underfull)\b', following):
                    message += (' ' if raw.endswith(' ') else '') + following.rstrip()
                else:
                    break
                raw = following
                i += 1
        kind = _log_kind(message, error)
        if not kind:
            continue
        code, severity = kind
        item = dict(code=code, severity=severity, message=message.strip())
        if source:
            item.update(file=source[1], line=int(source[2]))
        elif location := _INPUT_LINE.search(message):
            item['line'] = int(location[1])
            if location[2]:
                item['end_line'] = int(location[2])
        if page := re.search(r'\bon page (\d+)\b', message):
            item['page'] = int(page[1])
        if code.startswith('overfull-') and (amount := re.search(r'\(([\d.]+)pt too ', message)):
            item['overflow_pt'] = float(amount[1])
        pending = item if error and 'line' not in item else None
        diagnostics.append(item)
    return diagnostics


def _image_box(matrix):
    # A PDF image occupies the transformed unit square, including rotation/shear.
    a, b, c, d, x, y = matrix
    xs = x, a + x, c + x, a + c + x
    ys = y, b + y, d + y, b + d + y
    return [round(v, 6) for v in (min(xs), min(ys), max(xs), max(ys))]


def _geometry(pdf, tmp):
    draw = ['mutool', 'draw', '-q']
    # The default stext device discards glyphs outside the media box. Request
    # unclipped coordinates so entirely or partially lost text is still audited.
    script = tmp / 'boxes.js'
    script.write_text('''
var doc = new PDFDocument(scriptArgs[0]);
for (var i = 0; i < doc.countPages(); ++i) {
    var boxes = [];
    doc.loadPage(i).toStructuredText('mediabox-clip=no').walk({
        beginTextBlock: function() { boxes.push([]); },
        beginLine: function(box) { boxes[boxes.length - 1].push(box); }
    });
    print(JSON.stringify(boxes));
    gc();
}
''')
    data = subprocess.check_output(['mutool', 'run', script, pdf], stderr=subprocess.PIPE)
    text = [json.loads(line) for line in data.splitlines()]
    trace = tmp / 'trace.xml'
    subprocess.run([*draw, '-F', 'trace', '-o', trace, pdf], check=True, stderr=subprocess.PIPE)
    # Ignore the potentially large path/glyph streams. Only these two MuPDF
    # records are needed, and a trace can contain non-XML characters in glyphs.
    pages = []
    with trace.open('rb') as stream:
        for line in stream:
            if b'<page ' in line:
                box = line.split(b'mediabox="', 1)[1].split(b'"', 1)[0]
                images = []
                pages.append(([round(float(n), 6) for n in box.split()], images))
            elif b'<fill_image ' in line:
                matrix = line.split(b'transform="', 1)[1].split(b'"', 1)[0]
                images.append(_image_box(map(float, matrix.split())))
    if not pages or len(text) != len(pages):
        raise ValueError('inconsistent MuPDF page count')
    for (bounds, images), page in zip(pages, text):
        blocks = []
        for lines in page:
            # MuPDF can group distant columns on one baseline into one block.
            # Empty space between them must not dilute a covered text region.
            block = None
            for x0, y0, x1, y1 in sorted(lines):
                if x1 <= x0 or y1 <= y0:
                    continue
                if block is None or x0 > block[2]:
                    block = [x0, y0, x1, y1]
                    blocks.append(block)
                else:
                    block[1] = min(block[1], y0)
                    block[2] = max(block[2], x1)
                    block[3] = max(block[3], y1)
        yield bounds, blocks, images


def _area(box):
    return (box[2] - box[0]) * (box[3] - box[1])


def _overlap(a, b):
    return (max(0, min(a[2], b[2]) - max(a[0], b[0])),
            max(0, min(a[3], b[3]) - max(a[1], b[1])))


def _page_findings(bounds, blocks, images):
    """All boxes are MuPDF page points [left, top, right, bottom]."""
    left, top, right, bottom = bounds
    for kind, boxes, tolerance in (('text', blocks, 6), ('image', images, 1)):
        for box in boxes:
            if (box[0] < left - tolerance or box[1] < top - tolerance or
                    box[2] > right + tolerance or box[3] > bottom + tolerance):
                coords = ' '.join(f'{v:.2f}' for v in box)
                yield dict(code=f'pdf-{kind}-outside', bbox=box,
                           message=f'{kind} bbox outside page: [{coords}]')

    body = [b for b in blocks if b[1] >= 38 and b[3] <= bottom - top - 20]
    for image in images:
        if _area(image) > _area(bounds) * 0.70:
            continue
        for text in body:
            width, height = _overlap(text, image)
            coverage = width * height / _area(text)
            if coverage > 0.65:
                yield dict(code='pdf-image-over-text', bbox=text, related_bbox=image,
                           message=f'image covers {100 * coverage:.0f}% of a body text block')

    for i, text in enumerate(body):
        for j in range(i):
            other = body[j]
            width = min(text[2] - text[0], other[2] - other[0])
            height = min(text[3] - text[1], other[3] - other[1])
            if width <= 80 or height <= 8 or abs(text[1] - other[1]) / height >= 0.45:
                continue
            # Near-identical edges are intentional shadow/emboss duplicates.
            if all(abs(a - b) < 3 for a, b in zip(text, other)):
                continue
            dx, dy = _overlap(text, other)
            if dx / width > 0.80 and dy / height > 0.80:
                yield dict(code='pdf-text-overlap', bbox=text, related_bbox=other,
                           message='body text blocks substantially overlap')


def _audit(pdf, tmp):
    path = Path(pdf).absolute()
    pages = []
    for number, (bounds, blocks, images) in enumerate(_geometry(path, tmp), 1):
        pages.append(bounds)
        for finding in _page_findings(bounds, blocks, images):
            yield dict(file=pdf, page=number, severity='error', **finding)

    subprocess.run(['pdftoppm', '-q', '-r', '24', '-gray', '-png', path, tmp / 'page'],
                   check=True, stderr=subprocess.PIPE)
    rasters = sorted(tmp.glob('page-*.png'), key=lambda p: int(p.stem.split('-')[-1]))
    ink = subprocess.check_output(['identify', '-quiet', '-format', '%[fx:1-mean]\\n', *rasters],
                                  stderr=subprocess.PIPE).decode().splitlines()
    if len(ink) != len(pages):
        raise ValueError('inconsistent raster page count')
    for number, (value, bounds) in enumerate(zip(ink, pages), 1):
        if float(value) < 0.0005:
            yield dict(file=pdf, page=number, severity='error', code='pdf-blank-page',
                       bbox=bounds, message=f'appears blank (ink ratio {value})')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json', action='store_true', help='emit a single JSON report')
    parser.add_argument('pdf', metavar='PDF', nargs='*')
    args = parser.parse_args()
    diagnostics = []
    status = 0
    missing = next((name for name in ('mutool', 'pdftoppm', 'identify') if not shutil.which(name)), None)
    if not args.pdf:
        diagnostics.append(dict(code='usage', severity='error', message=parser.format_usage().strip()))
        status = 2
    elif missing:
        diagnostics.append(dict(code='missing-dependency', severity='error',
                                message=f'Missing PDF audit dependency: {missing}'))
        status = 2
    else:
        for pdf in args.pdf:
            if not Path(pdf).is_file():
                diagnostics.append(dict(file=pdf, code='missing-pdf', severity='error',
                                        message=f'Missing PDF: {pdf}'))
                continue
            try:
                with tempfile.TemporaryDirectory() as tmp:
                    diagnostics.extend(_audit(pdf, Path(tmp)))
            except subprocess.CalledProcessError as exc:
                detail = exc.stderr.decode(errors='replace').strip().splitlines()
                message = f'{exc.cmd[0]} exited with status {exc.returncode}'
                if detail:
                    message += ': ' + detail[-1]
                status = status or exc.returncode
                diagnostics.append(dict(file=pdf, code='audit-failed', severity='error', message=message))
            except (OSError, ValueError, KeyError, IndexError) as exc:
                diagnostics.append(dict(file=pdf, code='audit-failed', severity='error', message=str(exc)))
            else:
                if not args.json:
                    print(f'[audit] {pdf}')
        status = status or int(bool(diagnostics))
    if args.json:
        print(json.dumps(dict(ok=not diagnostics, diagnostics=diagnostics), ensure_ascii=False))
    else:
        for item in diagnostics:
            prefix = ''
            if 'file' in item and item['code'] != 'missing-pdf':
                prefix = item['file'] + ': '
            if 'page' in item:
                prefix += f"page {item['page']} "
            print(prefix + item['message'], file=sys.stderr)
        if not diagnostics:
            print('PDF visual audit passed.')
        elif args.pdf and not missing:
            print('PDF visual audit failed.', file=sys.stderr)
    return status


if __name__ == '__main__':
    sys.exit(main())
