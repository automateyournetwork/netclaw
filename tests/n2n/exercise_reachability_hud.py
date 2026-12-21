"""Chromium side of qualify_reachability_hud.py. Only ephemeral synthetic accounts and loopback."""
import json
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


def exercise(pw,origin,pin,password,folder,standards):
    assert urlsplit(origin).hostname=='127.0.0.1' and urlsplit(origin).scheme=='https'
    browser=pw.chromium.launch(args=['--ignore-certificate-errors-spki-list='+pin])
    errors=[]
    def login(name,width=1380):
        context=browser.new_context(viewport={'width':width,'height':950})
        context.route('**/*',lambda route:route.continue_() if route.request.url.startswith(origin+'/') else route.abort())
        page=context.new_page()
        page.set_default_timeout(20000)
        page.on('pageerror',lambda error:errors.append(type(error).__name__))
        page.on('response',lambda r:print('access',r.status,flush=True) if r.status>=400 and r.url.endswith('operator/access') else None)
        page.goto(origin+'/')
        page.get_by_label('Username',exact=True).fill(name)
        page.get_by_label('Password',exact=True).fill(password)
        page.get_by_role('button',name='Sign in',exact=True).click()
        section=page.get_by_role('region',name='Resource access')
        expect(section).to_be_visible()
        print('signed in',name,flush=True)
        return section
    def click(region,name):
        region.get_by_role('button',name=name,exact=True).click()
    def capture(region,name):
        expect(region.get_by_role('alert')).to_have_count(0)
        assert region.evaluate("el=>el.scrollWidth <= el.clientWidth+1 && el.getBoundingClientRect().right <= innerWidth+1"), 'horizontal overflow '+name
        if folder:
            output=Path(folder)
            stat=output.stat()
            assert not output.is_symlink() and stat.st_uid==os.getuid() and not stat.st_mode & 0o077
            shot=region.screenshot()
            file=output/(name+'.png')
            # Own only evidence from this fixture. A rerun writes to a fresh directory.
            with file.open('xb') as handle:
                handle.write(shot)
    for width in (1380,390):
        area=login('reader',width=width)
        panel=area.get_by_role('region',name='Flow reachability')
        expect(panel).to_be_visible()
        for name,value in [('Evidence profile','branch'),('Source IP','192.0.2.12'),
                           ('Destination IP','203.0.113.51'),('Port','443')]:
            panel.get_by_label(name,exact=True).fill(value)
        click(panel,'Analyze flow')
        answer=panel.get_by_role('region',name='Reachability result')
        expect(answer).to_be_visible(timeout=35000)
        if standards:
            expect(answer.get_by_text('BLOCKED',exact=True)).to_be_visible()
            expect(answer.get_by_text('Blocked by approved standards',exact=False)).to_be_visible()
            expect(answer.get_by_text('Expected route.next_hop',exact=False)).to_contain_text('198.51.100.20')
            expect(answer.get_by_role('button',name='Execute',exact=True)).to_have_count(0)
            capture(panel,'review-'+str(width))
        else:
            expect(answer.get_by_text('ALLOWED',exact=True)).to_be_visible()
            expect(answer.get_by_text('2 / 4',exact=True)).to_have_count(2)
            expect(answer.get_by_text('Observations (4)')).to_be_visible()
            capture(panel,'flow-'+str(width))
            answer.get_by_text('Observations (4)').click()
            expect(answer.get_by_text('edge · forward · route.lookup')).to_be_visible()
        panel.get_by_label('Port',exact=True).fill('22')
        expect(answer).to_have_count(0)
        click(panel,'Analyze flow')
        expect(panel.get_by_text('No verified result.',exact=False)).to_be_visible()
        expect(answer).to_have_count(0)
        click(area,'Refresh permissions')
        expect(panel.get_by_label('Evidence profile')).to_have_value('')
        area.page.context.close()
    foreign=login('second')
    expect(foreign.get_by_role('button',name='Refresh permissions')).to_be_visible()
    expect(foreign.get_by_role('region',name='Flow reachability')).to_have_count(0)
    assert not errors,errors
    browser.close()


if __name__=='__main__':
    with sync_playwright() as runner:
        exercise(runner,*json.load(sys.stdin))
