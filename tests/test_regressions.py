import io
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError

from func import ipinfo
from func.port_scan.port_taraması import port_taraması
from func.runtime import parse_ports, validate_scan
from settings import config_manager as cm


ROOT = Path(__file__).resolve().parents[1]


class RegressionTests(unittest.TestCase):
    def test_ports(self):
        self.assertEqual(parse_ports('22,80-82,22'), [22, 80, 81, 82])
        for value in ('', '-1', '0', '65536', '80-20', 'a', '22,'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_ports(value)
        self.assertEqual(len(parse_ports('1-65535')), 65535)

    def test_numeric_validation(self):
        invalid = (
            (0, 1),
            (-1, 1),
            (float('nan'), 1),
            (float('inf'), 1),
            (1, 0),
            (1, 1001),
            (1, True),
        )
        for timeout, workers in invalid:
            with self.subTest(timeout=timeout, workers=workers), self.assertRaises(ValueError):
                validate_scan(timeout, workers)

    def test_help_without_terminal(self):
        with tempfile.TemporaryDirectory() as folder:
            result = subprocess.run(
                [sys.executable, str(ROOT / 'Vscann.py'), '--help'],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=15,
                cwd=folder,
                env={**os.environ, 'VSCANN_CONFIG_DIR': folder},
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, '')
        self.assertIn('usage:', result.stdout)

    def test_menu_scans_report_ports_from_any_scanner(self):
        from func.port_scan import all_ports, port_range, secili_port, standart

        def scanner(ip, port, timeout):
            status = {22: 'open', 80: 'open|filtered', 81: 'filtered'}.get(port, 'closed')
            return {'port': port, 'status': status, 'time': '0.1'}

        scans = (
            (port_range, lambda **kw: port_range.port_range('192.0.2.1', 20, 90, **kw)),
            (secili_port, lambda **kw: secili_port.secili_port('192.0.2.1', [81, 80, 23, 22], **kw)),
            (standart, lambda **kw: standart.standart('192.0.2.1', **kw)),
            (all_ports, lambda **kw: all_ports.tum_portlar('192.0.2.1', **kw)),
        )
        for module, scan in scans:
            with self.subTest(module=module.__name__), patch.object(
                module.ping, 'ping_kontrol'
            ), patch.object(module.st, 'servis_tespit') as detect, patch.object(
                module.st, 'sonuc_yazdir'
            ), patch('sys.stdin', io.StringIO('')), patch('sys.stdout', io.StringIO()):
                scan(scanner_func=scanner, max_workers=4)
                self.assertEqual([call.args[1] for call in detect.call_args_list], [22, 80])

    def test_non_tty(self):
        with tempfile.TemporaryDirectory() as folder:
            data_dir = Path(folder)
            with patch.object(cm, 'DATA_DIR', data_dir), patch.object(
                cm, 'CONFIG_PATH', data_dir / 'config.json'
            ), patch.object(cm, '_memory', {}), patch('sys.stdin', io.StringIO('')):
                from func import helper_func

                self.assertIsNone(helper_func.get_key())

    def test_config_corruption(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'config.json'
            with patch.object(cm, 'CONFIG_PATH', path), patch.object(cm, '_memory', {}):
                for content in ('[1]', '{', 'null'):
                    with self.subTest(content=content):
                        path.write_text(content, encoding='utf-8')
                        self.assertEqual(cm.load(), {})
                self.assertTrue(cm.save({'lang': 'en'}))
                self.assertTrue(cm.save({'threads': 4}))
                self.assertEqual(cm.load(), {'lang': 'en', 'threads': 4})

    def test_config_types(self):
        from settings.set_loging import get_log_levels
        from settings.set_scan_opt import get_scan_opts

        stored = {'threads': -1, 'verbose': 'false', 'os_discovery': [], 'log_levels': None}
        with patch.object(cm, 'load', return_value=stored):
            self.assertEqual(
                get_scan_opts(), {'threads': 32, 'verbose': False, 'os_discovery': False}
            )
            self.assertFalse(any(get_log_levels().values()))

    def test_ipinfo_private_no_request(self):
        with patch('func.ipinfo.urlopen') as request:
            self.assertTrue(ipinfo.lookup('127.0.0.1')['bogon'])
            self.assertTrue(ipinfo.lookup('::1')['bogon'])
            request.assert_not_called()

    def test_ipinfo_response_and_token(self):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b'{"ip":"8.8.8.8","country":"US"}'
        with patch('func.ipinfo.urlopen', return_value=response) as request, patch.dict(
            os.environ, {'IPINFO_TOKEN': 'test-token'}
        ):
            self.assertEqual(ipinfo.lookup('8.8.8.8')['country'], 'US')
            outbound = request.call_args.args[0]
            self.assertNotIn('test-token', outbound.full_url)
            self.assertEqual(outbound.get_header('Authorization'), 'Bearer test-token')

    def test_ipinfo_http_errors(self):
        for status in (401, 403, 429, 500):
            error = HTTPError('https://ipinfo.io/', status, 'error', {}, None)
            with self.subTest(status=status), patch('func.ipinfo.urlopen', side_effect=error):
                with self.assertRaisesRegex(ValueError, str(status)):
                    ipinfo.lookup('8.8.8.8')

    def test_ipinfo_bad_json(self):
        response = MagicMock()
        with patch('func.ipinfo.urlopen', return_value=response):
            for value in (b'[]', b'not-json', b'{"error":"failed"}'):
                with self.subTest(value=value), self.assertRaises(ValueError):
                    response.__enter__.return_value.read.return_value = value
                    ipinfo.lookup('8.8.8.8')

    def test_tcp_loopback(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
            server.bind(('127.0.0.1', 0))
            port = server.getsockname()[1]
            self.assertEqual(port_taraması('127.0.0.1', port)['status'], 'closed')
            server.listen()
            self.assertEqual(port_taraması('127.0.0.1', port)['status'], 'open')

    def test_tcp_ipv6_loopback(self):
        try:
            server = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
        except OSError:
            self.skipTest('IPv6 is unavailable')
        with server:
            try:
                server.bind(('::1', 0))
            except OSError:
                self.skipTest('IPv6 loopback is unavailable')
            server.listen()
            self.assertEqual(port_taraması('::1', server.getsockname()[1])['status'], 'open')


if __name__ == '__main__':
    unittest.main()
