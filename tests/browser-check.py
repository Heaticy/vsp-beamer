"""Real Chromium checks. Playwright is a development dependency, never shipped."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from zipfile import ZipFile

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / 'scripts/vsp-beamer'
MOTION = ROOT / 'build/practice/Presentation-WebMotion/Presentation-WebMotion.pdf'


def unpack(archive, folder):
    with ZipFile(archive) as bundle:
        bundle.extractall(folder)
    return (folder / 'web/index.html').as_uri()


def motion(page, work):
    archive = work / 'motion.zip'
    subprocess.run([CLI, 'html', MOTION, '--base-dir', ROOT, '--output', work / 'motion',
                    '--zip', archive], check=True)
    dest = work / 'offline-motion'
    index = unpack(archive, dest)
    page.goto(index + '#4')
    video = page.locator('#stage video')
    expect(video).to_be_visible()
    start = video.evaluate('v => [v.currentTime, v.getVideoPlaybackQuality().totalVideoFrames]')
    page.wait_for_function('''([time, frames]) => {
        const v = document.querySelector('#stage video');
        return v && v.currentTime > time && v.getVideoPlaybackQuality().totalVideoFrames > frames;
    }''', arg=start)
    page.goto(index + '#6')
    badge = page.frame_locator('#stage iframe').locator('#mode-badge-txt')
    expect(badge).to_contain_text('O=0')
    first = page.locator('#stage iframe').element_handle()
    page.keyboard.press('PageDown')
    expect(badge).to_contain_text('O=1')
    assert first.evaluate('node => node.isConnected'), 'step restarted the iframe'
    page.goto('about:blank')
    # Exercise decoder fallback on a *separate extracted copy*, not the fixture.
    clip, = (dest / 'web/media').rglob('*.mp4')
    clip.write_bytes(b'not a video')
    page.goto(index + '#4')
    page.wait_for_function('''() => {
        const v = document.querySelector('#stage video');
        return v && v.error && getComputedStyle(v).visibility === 'hidden';
    }''')
    expect(page.locator('#stage img').last).to_be_visible()
    print('WebMotion: offline playback, retained iframe and poster fallback passed')


def teaching(page, work):
    source = ROOT / 'tests/layouts.tex'
    light = work / 'light.tex'
    light.write_text(source.read_text().replace('tutorial-tech-dark', 'tutorial-tech-light'))
    paths = json.loads(subprocess.check_output([
        CLI, 'build', source, '--all', '--light', light, '--output', work / 'paired',
        '--base-dir', ROOT, '--json'], cwd=ROOT))['outputs']
    index = unpack(paths['zip'], work / 'offline-teaching')
    page.goto(index)
    expect(page.locator('#links a[href="https://www.shanghaitech.edu.cn/"]').first).to_be_visible()
    title = page.locator('#textLayer > span').filter(has_text='Pipeline').first
    expect(title).to_be_attached()
    box = title.bounding_box()
    y = box['y'] + box['height'] / 2
    page.mouse.move(box['x'] + 1, y)
    page.mouse.down()
    page.mouse.move(box['x'] + box['width'] - 1, y, steps=12)
    page.mouse.up()
    assert 'Pipeline' in page.evaluate('getSelection().toString()')
    page.locator('#links a[href="#3"]').first.click()
    expect(page.locator('#links a[href="#1"]').first).to_be_visible()
    page.keyboard.press('Control+f')
    page.locator('#query').fill('流水线')
    expect(page.locator('#textLayer mark').first).to_contain_text('流水线')
    page.keyboard.press('Escape')
    page.goto(index + '#4')
    widget = page.frame_locator('#stage iframe')
    expect(widget.locator('#status')).to_have_text('active')
    expect(widget.locator('#step')).to_have_text('1 / 2')
    expect(widget.locator('#theme')).to_have_text('dark')
    page.keyboard.press('PageDown')
    expect(widget.locator('#step')).to_have_text('2 / 2')
    page.keyboard.press('l')
    expect(widget.locator('#theme')).to_have_text('light')
    expect(widget.locator('#step')).to_have_text('2 / 2')
    page.locator('#theme').click()
    expect(widget.locator('#theme')).to_have_text('dark')
    print('Teaching: selectable text, search, links, dual palettes and widget events passed')
    return paths['pdf']


def preview(page, work, pdf):
    source = work / 'live' / 'slides.pdf'
    source.parent.mkdir()
    shutil.copyfile(pdf, source)
    proc = subprocess.Popen([CLI, 'preview', source, '--base-dir', ROOT, '--watch'],
                            cwd=source.parent, stdout=subprocess.PIPE, text=True)
    try:
        url = proc.stdout.readline().strip()
        assert url.startswith('http://127.0.0.1:')
        page.goto(url + '#2')
        expect(page.locator('#textLayer')).to_contain_text('Writeback')
        # New input has a different second page. Reload must preserve the fragment.
        with page.expect_navigation(wait_until='load', timeout=30000):
            shutil.copyfile(MOTION, source)
        expect(page).to_have_url(url + '#2')
        expect(page.locator('#textLayer')).not_to_contain_text('Writeback')
        expect(page.locator('#stage img').last).to_be_visible()
    finally:
        proc.terminate()
        proc.wait(timeout=10)
    print('Preview: watched PDF reload preserved page 2')


def main(work):
    with sync_playwright() as runner:
        browser = runner.chromium.launch(executable_path=os.getenv('VSP_CHROMIUM'))
        context = browser.new_context(offline=True, reduced_motion='reduce')
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        motion(page, work)
        pdf = teaching(page, work)
        context.set_offline(False)
        preview(page, work, pdf)
        assert not errors, errors
        browser.close()


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as temporary:
        main(Path(temporary))
