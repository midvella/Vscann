"""Per-user configuration, atomic writes, and graceful read-only operation."""
import json
import os
from pathlib import Path
import tempfile
import threading
import warnings


def _user_home():
    if hasattr(os, 'geteuid') and os.geteuid() == 0 and os.environ.get('SUDO_UID'):
        try:
            import pwd
            return Path(pwd.getpwuid(int(os.environ['SUDO_UID'])).pw_dir)
        except (ImportError, KeyError, ValueError):
            pass
    return Path.home()


DATA_DIR = Path(os.environ.get('VSCANN_CONFIG_DIR') or _user_home() / '.config' / 'vscann')
CONFIG_PATH = DATA_DIR / 'config.json'
_lock = threading.RLock()
_memory = {}
_warned = False


def get_real_user():
    return os.environ.get('SUDO_UID'), os.environ.get('SUDO_GID')


def enforce_ownership(filepath):
    uid, gid = get_real_user()
    if uid and gid and hasattr(os, 'chown'):
        try:
            os.chown(filepath, int(uid), int(gid))
        except (OSError, ValueError):
            pass


def load():
    with _lock:
        try:
            with open(CONFIG_PATH, encoding='utf-8') as stream:
                data = json.load(stream)
            if not isinstance(data, dict):
                data = {}
        except (OSError, ValueError):
            data = {}
        return {**data, **_memory}


def save(new_data):
    global _warned
    with _lock:
        data = load()
        data.update(new_data)
        temporary = None
        try:
            parent = Path(CONFIG_PATH).parent
            parent.mkdir(parents=True, exist_ok=True)
            enforce_ownership(parent)
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=parent, delete=False) as stream:
                temporary = stream.name
                json.dump(data, stream, ensure_ascii=False, indent=4)
            enforce_ownership(temporary)
            os.replace(temporary, CONFIG_PATH)
            _memory.clear()
            return True
        except OSError as exc:
            _memory.update(new_data)
            if not _warned:
                warnings.warn(f'Configuration is session-only: {exc}')
                _warned = True
            return False
        finally:
            if temporary and os.path.exists(temporary):
                os.unlink(temporary)


def test_permissions():
    return os.access(Path(CONFIG_PATH).parent, os.W_OK)
