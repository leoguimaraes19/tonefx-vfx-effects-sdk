# SPDX-License-Identifier: MIT
"""login -> preview -> publish -> status -> withdraw -> logout against the local Firebase emulators, loaded with the
marketplace's own rules. Skipped unless they run (auth, firestore, storage, project demo-fxstudio) and
VFX_SDK_EMULATOR=1; see docs/publishing.md. The form post of the sign-in page is sent here the same way."""
import json
import os
import urllib.request
import uuid

import pytest

pytestmark = pytest.mark.skipif(os.environ.get('VFX_SDK_EMULATOR') != '1', reason='needs the Firebase emulators')

PROJECT = os.environ.get('VFX_SDK_PROJECT', 'demo-fxstudio')


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv('VFX_SDK_PROJECT', PROJECT)
    monkeypatch.setenv('VFX_SDK_CONFIG_DIR', str(tmp_path / 'config'))
    monkeypatch.delenv('VFX_SDK_REFRESH_TOKEN', raising=False)
    from tonefx_vfx import marketplace
    return marketplace.Settings()


def person(s, features):
    """an account of the emulator with these features -> (uid, refresh token)"""
    from tonefx_vfx import marketplace
    body = {'email': uuid.uuid4().hex + '@x.com', 'password': 'secret123', 'returnSecureToken': True}
    r = marketplace.request('%s/accounts:signUp?key=x' % s.auth, json.dumps(body).encode())
    url = '%sprojects/%s/databases/(default)/documents/access/%s' % (s.firestore, PROJECT, r['localId'])
    fields = {'features': marketplace.encode(features)}
    marketplace.request(url, json.dumps({'fields': fields}).encode(), headers={'Authorization': 'Bearer owner'}, method='PATCH')
    return r['localId'], r['refreshToken']


def press_confirm(s, ask_url, token, origin=None, state=None):
    """the form post of cloud/CliLogin.tsx -> HTTP status"""
    import urllib.error
    import urllib.parse
    q = urllib.parse.parse_qs(ask_url.split('?', 1)[1])
    form = urllib.parse.urlencode({'state': state or q['state'][0], 'token': token}).encode()
    head = {'Origin': origin or s.site, 'Content-Type': 'application/x-www-form-urlencoded'}
    req = urllib.request.Request('http://127.0.0.1:%s/callback' % q['port'][0], data=form, headers=head)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def browser(monkeypatch, s, token, statuses):
    """stands for the person's browser: a forged post from another site and one with another state first"""
    import threading
    import webbrowser

    def click(url):
        statuses.append(press_confirm(s, url, token, origin='https://evil.example'))
        statuses.append(press_confirm(s, url, token, state='x' * 32))
        statuses.append(press_confirm(s, url, token, origin='null'))       # what a real browser sends here
    monkeypatch.setattr(webbrowser, 'open', lambda url: threading.Thread(target=click, args=(url,)).start())


def run(capsys, *args):
    from tonefx_vfx.cli import main
    code = main([*args, '--json'])
    return code, json.loads(capsys.readouterr().out)


def test_publish_flow(env, tmp_path, monkeypatch, capsys):
    uid, token = person(env, ['publish'])
    assert run(capsys, 'init', str(tmp_path / 'ws'))[0] == 0
    monkeypatch.chdir(tmp_path / 'ws')
    assert run(capsys, 'new', 'my-drive', '--template', 'drive')[0] == 0

    code, out = run(capsys, 'whoami')
    assert code == 1 and 'vfx-sdk login' in out['error']
    statuses = []
    browser(monkeypatch, env, token, statuses)
    code, me = run(capsys, 'login', '--wait', '30')
    assert code == 0 and me['owner'] == uid and me['canPublish'], me
    assert statuses == [403, 403, 200]
    saved = tmp_path / 'config' / 'credentials.json'
    assert os.name == 'nt' or saved.stat().st_mode & 0o77 == 0
    assert run(capsys, 'whoami')[1]['owner'] == uid

    what = ['publish', 'my-drive', '--description', 'A soft overdrive for testing.', '--price', '0', '--license', 'MIT']
    code, out = run(capsys, *what)
    assert code == 1 and 'preview' in out['error']            # nothing is sent that was not heard
    assert run(capsys, 'preview', 'my-drive')[0] == 0
    code, out = run(capsys, *what)
    assert code == 1 and '--yes' in out['error']              # nor without a yes
    assert run(capsys, 'status')[1]['submissions'] == []
    code, out = run(capsys, *what, '--yes')
    assert code == 0 and out['result'] == 'sent version 1 for review', out
    assert out['submission']['flags'] == ['not tested on the pedal (as declared by the author)']
    code, out = run(capsys, *what, '--yes')
    assert code == 0 and out['result'].startswith('nothing to send')
    code, out = run(capsys, 'publish', 'my-drive', '--description', 'A soft overdrive, second text.', '--yes')
    assert code == 0 and out['result'] == 'sent version 2 for review', out
    rows = run(capsys, 'status')[1]['submissions']
    assert [r['status'] for r in rows] == ['withdrawn', 'pending']
    assert run(capsys, 'withdraw', rows[1]['id'], '--yes')[0] == 0

    # an effect that changed after the preview is held back
    path = tmp_path / 'ws' / 'effects' / 'my-drive' / 'effect.c'
    path.write_text(path.read_text().replace('.def = 40.0f', '.def = 41.0f'))
    code, out = run(capsys, *what, '--yes')
    assert code == 1 and 'changed since the preview' in out['error']

    assert run(capsys, 'logout')[1]['removed']
    assert not saved.exists() and run(capsys, 'status')[0] == 1


def test_without_publish_access_nothing_is_sent(env, tmp_path, monkeypatch, capsys):
    _, token = person(env, [])
    run(capsys, 'init', str(tmp_path / 'ws'))
    monkeypatch.chdir(tmp_path / 'ws')
    run(capsys, 'new', 'my-drive', '--template', 'drive')
    browser(monkeypatch, env, token, [])
    code, me = run(capsys, 'login', '--wait', '30')
    assert code == 0 and not me['canPublish']
    assert run(capsys, 'preview', 'my-drive')[0] == 0
    code, out = run(capsys, 'publish', 'my-drive', '--description', 'A soft overdrive for testing.', '--yes')
    assert code == 1 and 'publishing access' in out['error'], out


def test_login_gives_up(env, capsys):
    code, out = run(capsys, 'login', '--wait', '1', '--no-browser')
    assert code == 1 and 'in time' in out['error']


def test_a_source_outside_c_files_is_refused(tmp_path):
    from tonefx_vfx import SdkError, package
    (tmp_path / 'secret.json').write_text('{}')
    (tmp_path / 'fx').mkdir()
    with pytest.raises(SdkError):
        package.source_text(str(tmp_path / 'fx'), ['../secret.json'])
