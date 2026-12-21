"""Chromium side of qualify_hud.py. Only ephemeral synthetic accounts and loopback."""
import json
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


def exercise(pw,origin,pin,password,folder,suggestions=None):
    assert urlsplit(origin).hostname=='127.0.0.1' and urlsplit(origin).scheme=='https'
    browser=pw.chromium.launch(args=['--ignore-certificate-errors-spki-list='+pin])
    errors=[]
    def login(name,width=1380):
        context=browser.new_context(viewport={'width':width,'height':950})
        context.route('**/*',lambda route:route.continue_() if route.request.url.startswith(origin+'/') else route.abort())
        page=context.new_page()
        page.set_default_timeout(8000)
        page.on('pageerror',lambda error:errors.append(type(error).__name__))
        page.on('response',lambda r:print('access',r.status,flush=True) if r.status>=400 and r.url.endswith('operator/access') else None)
        page.goto(origin+'/')
        page.get_by_label('Username',exact=True).fill(name)
        page.get_by_label('Password',exact=True).fill(password)
        page.get_by_role('button',name='Sign in',exact=True).click()
        section=page.get_by_role('region',name='Configuration baselines')
        expect(section).to_be_visible()
        print('signed in',name,flush=True)
        return section
    def click(region,name):
        region.get_by_role('button',name=name,exact=True).click()
    def open_workspace(region,tenant='blue'):
        region.get_by_label('Tenant ID').fill(tenant)
        click(region,'Open workspace')
        expect(region.get_by_role('button',name='Standards',exact=True)).to_be_visible()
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
    author=login('author')
    open_workspace(author)
    click(author,'New draft')
    author.get_by_label('Standard ID').fill('management')
    author.get_by_label('Source ID').fill('guide')
    if suggestions:
        author.get_by_role('combobox',name='Source').select_option('model')
        author.get_by_label('AI suggestions JSON').fill(json.dumps(suggestions))
    else:
        author.get_by_label('Requirements, one per line').fill('Require SSH version 2')
    click(author,'Save for review')
    expect(author.get_by_text('Requested by',exact=False)).to_be_visible()
    expect(author.get_by_role('button',name='Approve',exact=True)).to_have_count(0)
    reviewer=login('reviewer')
    open_workspace(reviewer)
    click(reviewer,'Review')
    expect(reviewer.get_by_role('button',name='Approve',exact=True)).to_be_visible()
    if suggestions:
        expect(reviewer.get_by_text('AI suggestions. Verify',exact=False)).to_be_visible()
        expect(reviewer.get_by_text('http.enabled',exact=False).first).to_be_visible()
        print('Real local model output is an unapproved, source-linked draft',flush=True)
    capture(reviewer,'review')
    click(reviewer,'Approve')
    expect(reviewer.get_by_role('button',name='View version')).to_have_count(1)
    click(author,'Refresh workspace')
    click(author,'View version')
    click(author,'Activate')
    click(author,'Confirm activation')
    expect(author.get_by_text('1 active',exact=True)).to_be_visible()
    print('approved and activated management',flush=True)
    click(author,'Compliance')
    click(author,'Run assessment')
    expect(author.get_by_text('1 of 1 fully assessed')).to_be_visible()
    expect(author.get_by_text('Suggested change',exact=False)).to_be_visible()
    capture(author,'compliance')
    click(author,'Prepare service')
    author.get_by_label('Service request').fill('Set SSH to version 2')
    click(author,'Find requirements')
    expect(author.get_by_text('Validated proposal',exact=True).first).to_be_visible()
    expect(author.get_by_text('ssh.version',exact=True).first).to_be_visible()
    expect(author.get_by_text('No change authorized',exact=False).first).to_be_visible()
    capture(author,'management')
    click(author,'Compliance')
    click(author,'Run assessment')
    click(author,'Request exception')
    author.get_by_label('Justification').fill('Device replacement approved')
    expiry=author.page.evaluate("new Date(Date.now()+3600000-new Date().getTimezoneOffset()*60000).toISOString().slice(0,16)")
    author.get_by_label('Expires in local time').fill(expiry)
    click(author,'Submit for review')
    expect(author.get_by_text('Exception submitted',exact=False)).to_be_visible()
    click(reviewer,'Refresh workspace')
    click(reviewer,'Review')
    expect(reviewer.get_by_text('Device replacement approved',exact=True)).to_be_visible()
    click(reviewer,'Approve')
    expect(reviewer.get_by_text('approved exception',exact=True)).to_be_visible()
    click(author,'Run assessment')
    expect(author.get_by_text('active exception',exact=False)).to_be_visible()
    print('verified observed violation, independent exception and reassessment',flush=True)
    click(author,'Standards')
    click(author,'New draft')
    author.get_by_label('Source',exact=False).first.select_option('structured')
    path=Path(__file__).resolve().parents[2]/'mcp-servers/baseline-mcp/examples/vpn.json'
    author.get_by_label('Definition JSON').fill(path.read_text())
    click(author,'Save for review')
    expect(author.get_by_text('Service · vpn',exact=True)).to_be_visible()
    click(reviewer,'Refresh workspace')
    click(reviewer,'Review')
    click(reviewer,'Approve')
    expect(reviewer.get_by_role('button',name='View version')).to_have_count(2)
    click(author,'Refresh workspace')
    author.locator('.bs-line').filter(has_text='engineering').get_by_role('button',name='View version').click()
    click(author,'Activate')
    click(author,'Confirm activation')
    expect(author.get_by_text('2 active',exact=True)).to_be_visible()
    client=login('alice',390)
    open_workspace(client)
    expect(client.get_by_role('button',name='New draft',exact=True)).to_have_count(0)
    click(client,'Prepare service')
    client.get_by_label('Service request').fill('Create a new site-to-site VPN for a customer.')
    click(client,'Find requirements')
    client.get_by_label('peer · ipv4').fill('198.51.100.24')
    client.get_by_label('networks · prefixes').fill('192.0.2.0/24')
    client.get_by_label('routing',exact=False).select_option(label='bgp')
    click(client,'Continue')
    expect(client.get_by_label('asn · asn')).to_be_visible()
    capture(client,'question')
    client.get_by_label('asn · asn').fill('64512')
    click(client,'Continue')
    expect(client.get_by_text('Validated proposal',exact=True).first).to_be_visible()
    expect(client.get_by_text('ACME-VPN-YOW-PRI-BGP',exact=True).first).to_be_visible()
    expect(client.get_by_role('button',name='Execute',exact=True)).to_have_count(0)
    client.page.set_viewport_size({'width':1320,'height':940})
    capture(client,'proposal')
    click(client,'Edit inputs')
    client.get_by_label('routing',exact=False).select_option(label='static')
    click(client,'Revalidate')
    expect(client.get_by_text('ACME-VPN-YOW-PRI',exact=True).first).to_be_visible()
    assert '64512' not in client.text_content()
    assert client.page.evaluate("()=>![JSON.stringify(localStorage),JSON.stringify(sessionStorage)].join('').includes('ACME')")
    client.get_by_label('Tenant ID').fill('red')
    click(client,'Open workspace')
    expect(client.get_by_role('alert')).to_be_visible()
    assert 'ACME' not in client.text_content()
    assert not errors,errors
    print('verified BGP, static recomputation, denied tenant and no execution',flush=True)
    browser.close()


if __name__=='__main__':
    with sync_playwright() as runner:
        exercise(runner,*json.load(sys.stdin))
