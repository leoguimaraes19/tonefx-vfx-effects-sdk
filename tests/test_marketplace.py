# SPDX-License-Identifier: MIT
"""login -> preview -> publish -> status -> withdraw -> logout against the local Firebase emulators, loaded with the
marketplace's own rules. Skipped unless they run (auth, firestore, storage, project demo-fxstudio) and
VFX_SDK_EMULATOR=1; see docs/publishing.md. What the authorization page writes is written here the same way."""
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
    """an account of the emulator with these features -> (uid, ID token)"""
    from tonefx_vfx import marketplace
    body = {'email': uuid.uuid4().hex + '@x.com', 'password': 'secret123', 'returnSecureToken': True}
    r = marketplace.request('%s/accounts:signUp?key=x' % s.auth, json.dumps(body).encode())
    url = '%sprojects/%s/databases/(default)/documents/access/%s' % (s.firestore, PROJECT, r['localId'])
    fields = {'features': marketplace.encode(features)}
    marketplace.request(url, json.dumps({'fields': fields}).encode(), headers={'Authorization': 'Bearer owner'}, method='PATCH')
    return r['localId'], r['idToken']


def authorize(s, uid, token, agent):
    """the write of cloud/AuthorizeAgent.tsx, with the person's own token"""
    import datetime
    from tonefx_vfx import marketplace
    name = 'projects/%s/databases/(default)/documents/agents/%s' % (PROJECT, agent)
    expires = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=30)).strftime('%Y-%m-%dT%H:%M:%SZ')
    fields = {'owner': marketplace.encode(uid), 'ownerName': marketplace.encode('Ana'), 'expiresAt': {'timestampValue': expires}}
    write = {'update': {'name': name, 'fields': fields},
             'updateTransforms': [{'fieldPath': 'createdAt', 'setToServerValue': 'REQUEST_TIME'}]}
    marketplace.request('%sprojects/%s/databases/(default)/documents:commit' % (s.firestore, PROJECT),
                        json.dumps({'writes': [write]}).encode(), headers={'Authorization': 'Bearer ' + token})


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
    code, ask = run(capsys, 'login', '--no-wait', '--no-browser')
    assert code == 0 and not ask['authorized']
    agent = ask['url'].split('agent=')[1]
    assert run(capsys, 'whoami')[0] == 1                      # an identity alone is nothing
    authorize(env, uid, token, agent)
    code, me = run(capsys, 'whoami')
    assert code == 0 and me['owner'] == uid and me['agent'] == agent
    saved = tmp_path / 'config' / 'credentials.json'
    assert os.name == 'nt' or saved.stat().st_mode & 0o77 == 0

    what = ['publish', 'my-drive', '--description', 'A soft overdrive for testing.', '--price', '0', '--license', 'MIT']
    code, out = run(capsys, *what)
    assert code == 1 and 'preview' in out['error']            # nothing is sent that was not heard
    assert run(capsys, 'preview', 'my-drive')[0] == 0
    code, out = run(capsys, *what)
    assert code == 1 and '--yes' in out['error']              # nor without a yes
    assert run(capsys, 'status')[1]['submissions'] == []
    code, out = run(capsys, *what, '--yes')
    assert code == 0 and out['result'] == 'sent version 1 for review', out
    assert out['submission']['flags'] == ['não testado no pedal (declarado pelo autor)']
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

    assert run(capsys, 'logout')[1]['revoked']
    assert not saved.exists() and run(capsys, 'status')[0] == 1


def test_without_publish_access_the_page_cannot_authorize(env):
    import urllib.error
    from tonefx_vfx import login
    uid, token = person(env, [])
    fb, _ = login.start()
    with pytest.raises(urllib.error.HTTPError):
        authorize(env, uid, token, fb.uid)


def test_a_source_outside_c_files_is_refused(tmp_path):
    from tonefx_vfx import SdkError, package
    (tmp_path / 'secret.json').write_text('{}')
    (tmp_path / 'fx').mkdir()
    with pytest.raises(SdkError):
        package.source_text(str(tmp_path / 'fx'), ['../secret.json'])
