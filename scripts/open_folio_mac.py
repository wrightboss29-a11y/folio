"""Start or reuse the local Folio monitor (macOS source install, and the service bundled in the desktop apps)."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser

URL = 'http://127.0.0.1:8766'
ROOT = Path(__file__).resolve().parents[1]


def open_folio(app_window=False):
    """Prefer a standalone browser window when a supported Mac browser exists."""
    if app_window and sys.platform == 'darwin':
        browsers = (
            'Google Chrome.app/Contents/MacOS/Google Chrome',
            'Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
        )
        for relative in browsers:
            for app_root in (Path('/Applications'), Path.home() / 'Applications'):
                executable = app_root / relative
                if not executable.is_file():
                    continue
                try:
                    subprocess.Popen(
                        [str(executable), '--app=' + URL],
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        start_new_session=True,
                    )
                    return
                except OSError:
                    continue
    webbrowser.open(URL)


def healthy():
    try:
        with urllib.request.urlopen(URL + '/api/health', timeout=2) as response:
            payload = json.load(response)
        return payload.get('ok') is True and payload.get('version') == '0.3.0'
    except (OSError, ValueError, TypeError, AttributeError):
        return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--data-dir', required=True)
    parser.add_argument('--app-window', action='store_true')
    parser.add_argument('--service-only', action='store_true')
    args = parser.parse_args()
    data = Path(args.data_dir).expanduser().resolve()
    data.mkdir(parents=True, exist_ok=True, mode=0o700)
    if healthy():
        if not args.service_only:
            open_folio(args.app_window)
        return 0
    log_path = data / 'service-launch.log'
    # Append rather than replace logs. The service binds before opening its DB,
    # so an occupied port cannot cause a second monitor to use the same data.
    fd = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, 'a', encoding='utf-8') as log:
        process = subprocess.Popen([sys.executable, '-B', '-m', 'backend.server', '--host', '127.0.0.1',
                                    '--port', '8766', '--data-dir', str(data)],
                                   cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log,
                                   stderr=subprocess.STDOUT,
                                   **({'creationflags': 0x08000200} if sys.platform == 'win32' else {'start_new_session': True}))
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if process.poll() is not None:
            print('Folio did not start. Port 8766 may already be in use; see', log_path, file=sys.stderr)
            return 1
        if healthy():
            if not args.service_only:
                open_folio(args.app_window)
            return 0
        time.sleep(0.5)
    # Do not start a second process or terminate an initialization in progress.
    print('Folio is still starting. Check', log_path, 'before trying again.', file=sys.stderr)
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
