# SPDX-License-Identifier: MIT
"""No key and no token in anything that can be committed. The web API key of the marketplace is public by design and is
the only one allowed, in the one file that holds the configuration."""
import os
import re
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SECRETS = {
    'private key': re.compile(rb'-----BEGIN [A-Z ]*PRIVATE KEY'),
    'service account': re.compile(rb'"type"\s*:\s*"service_account"'),
    'ID token': re.compile(rb'eyJ[\w-]{20,}\.eyJ[\w-]{20,}\.'),
    'refresh token': re.compile(rb'AMf-vB[\w-]{40,}'),
    'API key': re.compile(rb'AIza[\w-]{35}'),
}
ALLOWED = {('API key', 'src/marketplace.py')}


def files():
    out = subprocess.run(['git', '-C', ROOT, 'ls-files', '-co', '--exclude-standard', '-z'], capture_output=True, check=True)
    return [p for p in out.stdout.decode().split('\0') if p]


def test_no_secret():
    found = []
    for path in files():
        with open(os.path.join(ROOT, path), 'rb') as f:
            data = f.read()
        found += [(name, path) for name, rx in SECRETS.items() if rx.search(data) and (name, path) not in ALLOWED]
        assert not re.search(r'adminsdk|(^|/)credentials\.json$|(^|/)\.env', path), path
    assert not found
