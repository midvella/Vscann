import errno
import socket
import threading
import time

acık_port = []
port_lock = threading.Lock()


def port_taraması(ip, port, timeout=0.5):
    started = time.monotonic()
    result = {'port': port, 'status': 'error', 'time': '0', 'protocol': 'tcp'}
    try:
        family = socket.AF_INET6 if ':' in ip else socket.AF_INET
        with socket.socket(family, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout)
            code = sock.connect_ex((ip, port))
        if code == 0:
            result['status'] = 'open'
        elif code in (errno.ECONNREFUSED, 10061):
            result['status'] = 'closed'
        elif code in (errno.EAGAIN, errno.ETIMEDOUT, errno.EHOSTUNREACH, errno.ENETUNREACH, 10060, 10065):
            result['status'] = 'filtered'
        else:
            result['reason'] = f'Socket error {code}'
    except socket.timeout:
        result['status'] = 'filtered'
    except OSError as exc:
        result['reason'] = str(exc)
    result['time'] = f'{time.monotonic() - started:.6f}'
    if result['status'] == 'open':
        with port_lock:
            acık_port.append((port, result['time']))
    return result
