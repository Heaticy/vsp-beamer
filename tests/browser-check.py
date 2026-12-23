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


def check_layout(page, searching=False):
    page.evaluate('''searching => {
        const root = document.documentElement;
        const viewport = `${innerWidth}x${innerHeight}`;
        if (root.scrollWidth > root.clientWidth || document.body.scrollWidth > root.clientWidth)
            throw Error(`${viewport}: horizontal overflow`);
        const visible = node => node.checkVisibility({opacityProperty:true, visibilityProperty:true});
        function bounds(id) {
            const node = document.getElementById(id);
            const box = node.getBoundingClientRect();
            if (!visible(node) || !box.width || !box.height || box.left < 0 || box.top < 0 ||
                box.right > innerWidth || box.bottom > innerHeight)
                throw Error(`${viewport}: hidden or clipped #${id}: ${JSON.stringify(box)}`);
            return box;
        }
        const stage = bounds('stage');
        function outsideStage(id) {
            const box = bounds(id);
            if (box.left < stage.right && stage.left < box.right &&
                box.top < stage.bottom && stage.top < box.bottom)
                throw Error(`${viewport}: #${id} ${JSON.stringify(box)} overlaps #stage ${JSON.stringify(stage)}`);
        }
        if (!searching || visible(document.getElementById('hud'))) outsideStage('hud');
        if (!searching || visible(document.getElementById('tools')))
            ['tools', 'theme', 'find', 'overview'].forEach(outsideStage);
        if (searching) ['search', 'query', 'count', 'prev', 'next', 'close'].forEach(outsideStage);
    }''', searching)


def controls(page, touch=False):
    activate = page.tap if touch else page.click
    expect(page.locator('#textLayer')).to_contain_text('Pipeline')
    if not touch:
        page.locator('#stage').hover()
    activate('#theme')
    expect(page.locator('html')).to_have_attribute('data-theme', 'light')
    expect(page.locator('#hud')).not_to_be_empty()
    expect(page.locator('#hud')).not_to_have_css('opacity', '0')
    check_layout(page)
    activate('#theme')
    expect(page.locator('html')).to_have_attribute('data-theme', 'dark')
    activate('#find')
    query = page.locator('#query')
    expect(query).to_be_focused()
    query.fill('写回')
    expect(page.locator('#textLayer mark')).to_have_text('写回')
    check_layout(page, searching=True)
    count = page.locator('#count')
    first = count.inner_text()
    activate('#next')
    expect(count).not_to_have_text(first)
    activate('#prev')
    expect(count).to_have_text(first)
    activate('#close')
    expect(page.locator('#search')).to_be_hidden()
    activate('#overview')
    expect(page.locator('#grid')).to_be_visible()
    activate('#grid button:first-child')
    expect(page.locator('#grid')).to_be_hidden()
    expect(page.locator('#textLayer')).to_contain_text('Pipeline')


def teaching(page, work, errors):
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
    page.goto(index + '#1')
    controls(page)
    page.keyboard.press('f')
    page.wait_for_function('() => !!document.fullscreenElement')
    controls(page)
    page.keyboard.press('f')
    page.wait_for_function('() => !document.fullscreenElement')
    for width, height in [(390, 844), (844, 390)]:
        with page.context.browser.new_context(offline=True, reduced_motion='reduce', is_mobile=True,
                                              has_touch=True, viewport={'width': width, 'height': height}) as context:
            phone = context.new_page()
            phone.on('pageerror', lambda error: errors.append(str(error)))
            phone.goto(index)
            controls(phone, touch=True)
    print('Teaching: desktop, fullscreen, portrait and landscape controls clear the slide')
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
        context = browser.new_context(offline=True, reduced_motion='reduce', viewport={'width': 1280, 'height': 720})
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        motion(page, work)
        pdf = teaching(page, work, errors)
        context.set_offline(False)
        preview(page, work, pdf)
        assert not errors, errors
        browser.close()


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as temporary:
        main(Path(temporary))
