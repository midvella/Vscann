"""Rootless IPinfo lookup using Python's HTTPS client."""
import ipaddress
import json
import os
import socket
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from urllib.parse import quote


def lookup(target=None, timeout=10):
    address = None
    if target:
        try:
            address = ipaddress.ip_address(target.strip())
        except ValueError:
            try:
                address = ipaddress.ip_address(socket.getaddrinfo(target, None, type=socket.SOCK_STREAM)[0][4][0])
            except OSError as exc:
                raise ValueError('IP/hostname could not be resolved.') from exc
        if not address.is_global:
            return {'ip': str(address), 'bogon': True, 'source': 'local',
                    'message': 'Non-public address; geolocation is unavailable.'}
    path = quote(str(address), safe=':') + '/json' if address else 'json'
    headers = {'Accept': 'application/json', 'User-Agent': 'Vscann/1.0'}
    token = os.environ.get('IPINFO_TOKEN')
    if token:
        headers['Authorization'] = 'Bearer ' + token
    try:
        with urlopen(Request('https://ipinfo.io/' + path, headers=headers), timeout=timeout) as response:
            data = json.loads(response.read(1024 * 1024).decode('utf-8'))
        if not isinstance(data, dict) or 'ip' not in data or data.get('error'):
            raise ValueError('Invalid IPinfo response.')
        return data
    except HTTPError as exc:
        raise ValueError(f'IPinfo HTTP {exc.code}: check token, API access and request quota.') from None
    except (URLError, OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError('IPinfo request failed; check connectivity and TLS certificates.') from None


def menu():
    try:
        target = input('IP / hostname (empty = public IP): ').strip()
        print(json.dumps(lookup(target or None), indent=2, ensure_ascii=False))
    except ValueError as exc:
        print(f'[!] {exc}')
    input('\nEnter: ')
