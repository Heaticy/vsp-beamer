"""Exercise actual XeLaTeX failures, successful exports and PDF-only audit."""

import json
from pathlib import Path
import subprocess
import tempfile
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / 'scripts/vsp-beamer'


def command(*args, success=True):
    proc = subprocess.run([CLI, *args, '--json'], cwd=ROOT, capture_output=True, text=True)
    if not proc.stdout:
        raise RuntimeError(proc.stderr)
    report = json.loads(proc.stdout)
    if (proc.returncode == 0) != success or report['ok'] != success:
        raise AssertionError((report, proc.stderr))
    return report


def check(work):
    source = ROOT / 'tests/layouts.tex'
    light = work / 'light.tex'
    light.write_text(source.read_text().replace('tutorial-tech-dark', 'tutorial-tech-light'))
    out = work / 'export'
    data = command('build', source, '--light', light, '--all', '--strict', '--output', out)
    pdf = Path(data['outputs']['pdf'])
    original = pdf.read_bytes()
    command('audit', pdf, data['outputs']['light_pdf'])
    with ZipFile(data['outputs']['zip']) as bundle:
        assert bundle.testzip() is None
        assert bundle.read('web/index.html') == Path(data['outputs']['html']).read_bytes()
        assert any(name.endswith('/vsp-widget.js') for name in bundle.namelist())

    # Keep the last good artifacts at the destination even on compiler failure.
    broken = work / source.name
    broken.write_text(r'\documentclass{article}\begin{document}\UnknownVSPCommand\end{document}')
    failed = command('build', broken, '-o', out, success=False)
    assert failed['diagnostics'] and pdf.read_bytes() == original
    broken.write_text(r'\documentclass{article}\begin{document}\noindent\rule{2\linewidth}{1pt}\end{document}')
    failed = command('build', broken, '--strict', '-o', out, success=False)
    assert any(d['code'] == 'overfull-hbox' and d['overflow_pt'] > 0 for d in failed['diagnostics'])
    assert pdf.read_bytes() == original

    # These overlays are legal to TeX. Two texts share a baseline, but only
    # the middle one is obscured; half the other one lies outside the crop.
    broken.write_text(r'''\documentclass{article}
\usepackage{graphicx,tikz}\pagestyle{empty}
\begin{document}
\begin{tikzpicture}[remember picture,overlay]
\node at (current page.center) {Body text in the middle};
\node at (current page.center) {\includegraphics[width=175pt]{practice/Presentation-WebMotion/media/gaussian-motion.png}};
\node at (current page.west) {Text outside the page boundaries};
\node at (current page.east) {\includegraphics[width=80pt]{practice/Presentation-WebMotion/media/gaussian-motion.png}};
\end{tikzpicture}\null
\end{document}''')
    overlays = command('build', broken, '-o', work / 'overlays')['outputs']['pdf']
    issues = command('audit', overlays, success=False)['diagnostics']
    boxes = {d['code']: d['bbox'] for d in issues if d['page'] == 1}
    assert boxes['pdf-text-outside'][0] < 0 < boxes['pdf-image-over-text'][0]
    assert 'pdf-image-outside' in boxes

    # TeX considers this legal but the rendered page contains no ink.
    broken.write_text(r'\documentclass{article}\pagestyle{empty}\begin{document}\null\end{document}')
    blank = command('build', broken, '-o', work / 'blank')['outputs']['pdf']
    audit = command('audit', blank, success=False)
    assert any(d.get('page') == 1 and 'blank' in d['code'].lower() for d in audit['diagnostics'])
    before = Path(data['outputs']['html']).read_bytes()
    command('build', source, '--all', '--light', blank, '-o', out, success=False)
    assert before == Path(data['outputs']['html']).read_bytes() and pdf.read_bytes() == original
    print('CLI: paired exports, native diagnostics, blank-page audit and failure preservation passed')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(tmp))
