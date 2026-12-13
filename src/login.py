# SPDX-License-Identifier: MIT
"""Authorizing this tool to publish for a person, and using that authorization.

The tool creates an anonymous identity of its own (it can do nothing), and the person, signed in on the marketplace in
their browser, authorizes that identity: agents/<uid> = {owner, expiresAt}. No password, no token of theirs ever comes
here. What is stored on this computer is the tool's own identity, in credentials.json (only the user reads it).
"""
import datetime
import hashlib
import json
import os
import time
import urllib.error
import webbrowser

from . import SdkError
from .marketplace import ACCESS_HELP, Firebase, Settings, anonymous_account

EXPIRED = 'not authorized (or the authorization expired or was revoked): run "vfx-sdk login"'


def config_dir():
    return (os.environ.get('VFX_SDK_CONFIG_DIR')
            or os.path.join(os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config'), 'tonefx-vfx'))


def _path():
    return os.path.join(config_dir(), 'credentials.json')


def load(settings):
    try:
        with open(_path(), encoding='utf-8') as f:
            data = json.load(f)
    except (FileNotFoundError, ValueError):
        return None
    return data if data.get('project') == settings.project else None


def save(data):
    os.makedirs(config_dir(), mode=0o700, exist_ok=True)
    fd = os.open(_path(), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump(data, f)


def code_of(uid):
    """what the person types on the page; the page computes the same from the uid (cloud/AuthorizeAgent.tsx)"""
    h = hashlib.sha256(uid.encode()).hexdigest()[:8].upper()
    return h[:4] + '-' + h[4:]


def _expired(grant):
    text = str(grant.get('expiresAt', '')).replace('Z', '+00:00')
    try:
        head, zone = text[:19], text[19:]
        at = datetime.datetime.fromisoformat(head + (zone[zone.find('+'):] if '+' in zone else '+00:00'))
    except ValueError:
        return True
    return at <= datetime.datetime.now(datetime.timezone.utc)


def _grant(fb):
    try:
        grant = fb.get('agents/' + fb.uid)
    except urllib.error.HTTPError as e:
        raise SdkError('the marketplace refused to say whether this tool is authorized (%d)' % e.code)
    return grant if grant and not _expired(grant) else None


class Session:
    def __init__(self, fb, owner, name, agent, expires=None):
        self.fb, self.owner, self.name, self.agent, self.expires = fb, owner, name, agent, expires

    def as_dict(self):
        return {'owner': self.owner, 'name': self.name, 'agent': self.agent, 'expiresAt': self.expires}


def session():
    """-> who publishes. VFX_SDK_REFRESH_TOKEN (an account of an automation that only has `publish`) comes first"""
    settings = Settings()
    token = os.environ.get('VFX_SDK_REFRESH_TOKEN')
    if token:
        fb = Firebase(settings, token)
        profile = fb.get('users/' + fb.uid) or {}
        return Session(fb, fb.uid, (profile.get('name') or 'ToneFX')[:60], None)
    saved = load(settings)
    if not saved:
        raise SdkError(EXPIRED)
    fb = Firebase(settings, saved['refresh_token'])
    grant = _grant(fb)
    if not grant:
        raise SdkError(EXPIRED)
    return Session(fb, grant['owner'], grant.get('ownerName') or 'Criador', fb.uid, grant.get('expiresAt'))


def start():
    """the tool's identity (kept if it has one) -> (Firebase, {'url', 'code'} the person needs)"""
    settings = Settings()
    saved = load(settings)
    fb = None
    if saved:
        try:
            fb = Firebase(settings, saved['refresh_token'])
        except SdkError:
            fb = None
    if fb is None:
        _, token = anonymous_account(settings)
        fb = Firebase(settings, token)
        save({'project': settings.project, 'refresh_token': token})
    return fb, {'url': '%s/#/authorize-agent?agent=%s' % (settings.site, fb.uid), 'code': code_of(fb.uid)}


def login(say, wait=600, open_browser=True):
    """-> (Session or None when `wait` is 0, {'url', 'code'})"""
    fb, ask = start()
    if _grant(fb):
        return session(), ask
    say('To authorize this tool, open\n\n    %(url)s\n\nsign in, and type the code   %(code)s\n' % ask)
    if open_browser:
        webbrowser.open(ask['url'])
    if not wait:
        return None, ask
    end = time.monotonic() + wait
    while time.monotonic() < end:
        time.sleep(3)
        if _grant(fb):
            return session(), ask
    raise SdkError('no authorization yet. The same code stays valid: authorize and run "vfx-sdk whoami". '
                   'If the page offers no button, the account needs publishing access: ' + ACCESS_HELP)


def logout():
    """revoke this tool's authorization and forget its identity -> True when there was one"""
    settings = Settings()
    saved = load(settings)
    if not saved:
        return False
    try:
        fb = Firebase(settings, saved['refresh_token'])
        if fb.get('agents/' + fb.uid):
            fb.delete('agents/' + fb.uid)
        fb.delete_account()
    except (SdkError, urllib.error.HTTPError):
        pass                                     # the local identity goes either way; the person can revoke on the site
    os.remove(_path())
    return True
