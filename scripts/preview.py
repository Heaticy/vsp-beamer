#!/usr/bin/env python3
"""Build and serve a private local preview of a VSP-Beamer deck."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import mimetypes
import os
from pathlib import Path
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
from urllib.parse import unquote


HERE = Path(__file__).resolve().parent
SKIP = {'build', 'out', 'dist', 'output', 'cache', '__pycache__', 'node_modules', 'tmp', 'temp'}
EXTENSIONS = set('''tex sty cls def cfg clo ltx bib bst tikz pgf pdf eps ps svg png jpg jpeg gif
                    bmp webp avif ico html htm css js mjs json wasm xml csv dat txt md glsl
                    woff woff2 ttf otf mp4 webm mov m4v ogv mp3 wav ogg vtt'''.split())
RELOAD = b'''<script>
(async function poll() {
  try {
    const r = await fetch('/__vsp_revision', {cache:'no-store'});
    if (r.ok && await r.text() !== '%d') return location.reload();
  } catch (error) { console.warn('Preview disconnected', error); }
  setTimeout(poll, 750);
})();
</script>'''


def snapshot(args, work):
    inputs = {p.resolve() for p in (args.input, args.light) if p}
    roots = {p.parent for p in inputs}
    if args.base_dir:
        roots.add(args.base_dir.resolve())
    # The exporter also resolves relative media against the invocation directory.
    cwd = Path.cwd()
    if cwd not in (Path.home(), cwd.parent):
        roots.add(cwd)
    if HERE.name == 'scripts':
        roots.update([HERE.parent / 'themes', HERE.parent / 'shared-assets'])
    else:
        roots.add(HERE.parents[1] / 'tex')
    inputs.add(HERE / 'web-player.html')
    state = {}

    def record(path):
        try:
            s = path.stat()
        except FileNotFoundError:  # editor rename or deletion during the scan
            return
        state[path] = (s.st_mtime_ns, s.st_size, s.st_ino)

    for path in inputs:
        record(path)
    seen = set()
    for root in roots:
        for directory, dirs, files in os.walk(root):
            if directory in seen:
                dirs.clear()
                continue
            seen.add(directory)
            parent = Path(directory)
            dirs[:] = [d for d in dirs if not d.startswith('.') and d not in SKIP
                       and parent / d != work]
            for name in files:
                if not name.startswith('.') and name.rpartition('.')[2].lower() in EXTENSIONS:
                    record(parent / name)
    return state


def open_asset(root, parts):
    # Pin each directory while descending. Never follow even an intermediate link.
    flags = os.O_RDONLY | os.O_NOFOLLOW
    fd = os.open(root, flags | os.O_DIRECTORY)
    try:
        for name in parts[:-1]:
            child = os.open(name, flags | os.O_DIRECTORY, dir_fd=fd)
            os.close(fd)
            fd = child
        stream = os.fdopen(os.open(parts[-1], flags | os.O_NONBLOCK, dir_fd=fd), 'rb')
    finally:
        os.close(fd)
    if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
        stream.close()
        raise FileNotFoundError(parts[-1])
    return stream


class Preview(BaseHTTPRequestHandler):
    def log_request(self, code='-', size='-'):
        # Do not log every successful browser poll.
        if int(code) >= 400:
            super().log_request(code, size)

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        if self.headers.get('Host') not in {self.server.authority, f'localhost:{self.server.server_port}'}:
            self.send_error(403)
            return
        path = unquote(self.path.partition('?')[0])
        if path == '/__vsp_revision':
            self.send_bytes(str(self.server.revision).encode(), 'text/plain')
            return
        parts = ['index.html'] if path == '/' else path[1:].split('/')
        if (not path.startswith('/') or '\\' in path or '\0' in path
                or any(not p or p.startswith('.') for p in parts)):
            self.send_error(404)
            return
        try:
            with self.server.lock:
                revision = self.server.revision
                stream = open_asset(self.server.root, parts)
        except (OSError, ValueError):
            self.send_error(404)
            return
        with stream:
            try:
                if self.server.watch and parts == ['index.html']:
                    # The player's #N fragment survives location.reload().
                    self.send_bytes(stream.read() + RELOAD % revision, 'text/html; charset=utf-8')
                else:
                    self.send_file(stream, mimetypes.guess_type(parts[-1])[0] or 'application/octet-stream')
            except (BrokenPipeError, ConnectionResetError):
                return  # Browser cancelled an in-flight media request.

    def headers_for(self, mime, size):
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(size))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()

    def send_bytes(self, data, mime):
        self.send_response(200)
        self.headers_for(mime, len(data))
        if self.command != 'HEAD':
            self.wfile.write(data)

    def send_file(self, stream, mime):
        # Single byte ranges allow seeking in large videos without buffering them.
        size = os.fstat(stream.fileno()).st_size
        match = re.fullmatch(r'bytes=([0-9]{0,20})-([0-9]{0,20})', self.headers.get('Range', ''))
        start, end = 0, size - 1
        if match and any(match.groups()):
            left, right = match.groups()
            if left:
                start = int(left)
                if right:
                    end = min(end, int(right))
            else:
                start = max(0, size - int(right))
            if start > end:
                self.send_response(416)
                self.send_header('Content-Range', f'bytes */{size}')
                self.headers_for(mime, 0)
                return
            self.send_response(206)
            self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
        else:
            self.send_response(200)
        remaining = end - start + 1
        self.send_header('Accept-Ranges', 'bytes')
        self.headers_for(mime, remaining)
        if self.command == 'HEAD':
            return
        stream.seek(start)
        while remaining:
            chunk = stream.read(min(remaining, 128 * 1024))
            if not chunk:
                break
            self.wfile.write(chunk)
            remaining -= len(chunk)


def build(args, work, server, stop):
    # Build into a separate generation. Existing requests retain open file
    # descriptors even after the old generation has been unlinked.
    output = work / str(server.revision + 1)
    output.mkdir()
    command = [sys.executable, '-B', HERE / 'deck.py', args.input, '--all', '--output', output]
    if args.light:
        command.extend(['--light', args.light])
    if args.base_dir:
        command.extend(['--base-dir', args.base_dir])
    command.append('--json')
    try:
        with subprocess.Popen(command, stdout=sys.stderr, start_new_session=True,
                              env=dict(os.environ, TMPDIR=str(work))) as child:
            while child.poll() is None:
                if stop.wait(0.1):
                    try:
                        os.killpg(child.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    return False
        if child.returncode:
            raise subprocess.CalledProcessError(child.returncode, command)
        root = output / 'web'
        if output.is_symlink():
            raise ValueError('unexpected symlink at build destination')
        open_asset(root, ['index.html']).close()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f'Preview build failed: {error}', file=sys.stderr, flush=True)
        if output.is_symlink():
            output.unlink()
        elif output.exists():
            shutil.rmtree(output)
        return False
    with server.lock:
        previous = server.root
        server.root = root
        server.revision += 1
    if previous:
        shutil.rmtree(previous.parent)
    return True


def serve(args, work, server, stop):
    server.authority = f'127.0.0.1:{server.server_port}'
    server.watch = args.watch
    server.lock = threading.Lock()
    server.root = None
    server.revision = 0
    if args.watch:
        state = snapshot(args, work)
    if not build(args, work, server, stop):
        return 0 if stop.is_set() else 1
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        print(f'http://{server.authority}/', flush=True)
        if not args.watch:
            stop.wait()
        else:
            while not stop.wait(0.6):
                current = snapshot(args, work)
                if current != state:
                    state = current
                    build(args, work, server, stop)
    finally:
        server.shutdown()
        thread.join()
    return 0


def main():
    parser = argparse.ArgumentParser(prog='vsp-beamer preview', description=__doc__)
    parser.add_argument('input', type=Path, metavar='INPUT.tex|INPUT.pdf')
    parser.add_argument('--light', type=Path, metavar='SECOND')
    parser.add_argument('--base-dir', type=Path, metavar='DIR')
    parser.add_argument('--port', type=int, default=0, metavar='N', help='loopback port (default: automatic)')
    parser.add_argument('--watch', action='store_true', help='rebuild and reload on source or asset changes')
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error('port must be between 0 and 65535')
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    try:
        with ThreadingHTTPServer(('127.0.0.1', args.port), Preview) as server:
            with tempfile.TemporaryDirectory(prefix='vsp-preview-') as tmp:
                return serve(args, Path(tmp).resolve(), server, stop)
    except OSError as error:
        parser.exit(1, f'{parser.prog}: {error}\n')


if __name__ == '__main__':
    sys.exit(main())
