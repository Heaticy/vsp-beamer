"""Build native XeLaTeX presentations; optionally export the resulting PDFs."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from diagnostics import log_diagnostics

HERE = Path(__file__).resolve().parent


def compile_tex(source, tmp, diagnostics=None, *, verbose=False):
    # Work beside the source for relative includes. In an installation or TDS
    # archive, share/web/ and tex/ live under the same prefix.
    if HERE.name == 'scripts':
        paths = [HERE.parent / 'themes', HERE.parent / 'shared-assets']
    else:
        paths = [HERE.parents[1] / 'tex']
    inputs = [f'{path}//' for path in paths] + [str(Path.cwd()), os.getenv('TEXINPUTS', ''), '']
    run = subprocess.run(['latexmk', '-xelatex', '-interaction=nonstopmode', '-halt-on-error',
                          '-file-line-error', f'-outdir={tmp}', source], cwd=source.parent,
                         env=dict(os.environ, TEXINPUTS=os.pathsep.join(inputs)),
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors='replace')
    log = tmp / source.with_suffix('.log').name
    # The final engine pass matters: references can be unresolved on pass one.
    issues = log_diagnostics(log.read_text(errors='replace') if log.is_file() else run.stdout)
    if diagnostics is not None:
        for item in issues:
            item.setdefault('file', str(source))
        diagnostics.extend(issues)
    if verbose or diagnostics is None:
        print(run.stdout, file=sys.stderr, end='')
    pdf = tmp / source.with_suffix('.pdf').name
    if run.returncode or not pdf.is_file():
        raise ValueError(f'XeLaTeX build failed for {source}:\n{run.stdout[-1600:]}')
    return pdf


def build(args, diagnostics):
    sources = [args.input.resolve(strict=True)]
    if args.light:
        sources.append(args.light.resolve(strict=True))
    out = args.output or Path('build') / args.input.stem
    if out.is_symlink():
        raise ValueError(f'refusing symlink output: {out}')
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    stem = args.input.stem
    outputs = {'pdf': out / f'{stem}.pdf'}
    if args.light:
        outputs['light_pdf'] = out / f'{stem}-light.pdf'
    for target in outputs.values():
        if target.is_symlink() or target in sources or (target.exists() and not target.is_file()):
            raise ValueError(f'choose another output directory: {target}')
    with tempfile.TemporaryDirectory(dir=out.parent) as staging:
        staged = []
        for i, source in enumerate(sources):
            work = Path(staging) / str(i)
            work.mkdir()
            if source.suffix.lower() == '.tex':
                pdf = compile_tex(source, work, diagnostics, verbose=not args.json)
            elif source.suffix.lower() == '.pdf':
                subprocess.run(['pdfinfo', source], check=True, stdout=subprocess.DEVNULL)
                pdf = work / source.name
                shutil.copyfile(source, pdf)
            else:
                raise ValueError(f'expected a .tex or .pdf input: {source}')
            staged.append(pdf)
        if args.strict and any(item['severity'] == 'error' for item in diagnostics):
            return {}
        if args.all:
            web, bundle = out / 'web', out / f'{stem}_web.zip'
            cmd = [sys.executable, '-B', HERE / 'export-html.py', staged[0], '--output', web,
                   '--zip', bundle, '--title', stem, '--source-dir', sources[0].parent]
            if args.light:
                cmd.extend(['--light', staged[1], '--light-base-dir', sources[1].parent])
            for base in args.base_dir:
                cmd.extend(['--base-dir', base])
            result = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                    text=True, errors='replace')
            if result.returncode:
                raise ValueError(result.stderr.strip() or 'HTML export failed')
        # Only publish the PDFs after every requested medium has succeeded.
        for pdf, target in zip(staged, outputs.values()):
            pdf.replace(target)
        if args.all:
            outputs.update(html=web / 'index.html', zip=bundle)
    return {kind: str(path) for kind, path in outputs.items()}


def main():
    parser = argparse.ArgumentParser(prog='vsp-beamer build', description=__doc__)
    parser.add_argument('input', type=Path, metavar='INPUT.tex|INPUT.pdf')
    parser.add_argument('--light', type=Path, help='matching light edition (.tex or .pdf)')
    parser.add_argument('--output', '-o', type=Path, help='output directory (default: build/<stem>)')
    parser.add_argument('--all', action='store_true', help='also create web/index.html and <stem>_web.zip')
    parser.add_argument('--base-dir', type=Path, action='append', default=[], help='media directory (repeatable)')
    parser.add_argument('--json', action='store_true', help='report diagnostics and output paths as JSON')
    parser.add_argument('--strict', action='store_true', help='reject layout errors before publishing')
    args = parser.parse_args()
    issues = []
    try:
        outputs = build(args, issues)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        outputs = {}
        issues.append(dict(code='BUILD_FAILED', severity='error', message=str(error)))
    if args.json:
        print(json.dumps(dict(ok=bool(outputs), outputs=outputs, diagnostics=issues), ensure_ascii=False))
    else:
        for issue in issues:
            print(f"{issue['code']}: {issue['message']}", file=sys.stderr)
        for path in outputs.values():
            print(path)
    return int(not outputs)


if __name__ == '__main__':
    sys.exit(main())
