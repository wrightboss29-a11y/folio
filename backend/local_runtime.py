"""Resume the explicitly configured Windows model after a removable drive returns."""
import datetime as dt
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import threading
import time

from .research import ai


class LocalRuntime:
    def __init__(self, root, directory, store, config, on_ready=None, managed=None):
        self.root = Path(root).resolve()
        self.directory = Path(directory).resolve()
        self.store = store
        self.config = config
        self.on_ready = on_ready
        self.managed = (os.name == 'nt' and os.environ.get('FOLIO_LOCAL_ENGINE') == 'llamacpp'
                        and os.environ.get('FOLIO_LOCAL_URL', '').rstrip('/') == 'http://127.0.0.1:1235') if managed is None else managed
        self.stop = threading.Event()
        self.wake = threading.Event()
        self.lock = threading.Lock()
        self.state = {'managed': self.managed, 'status': 'checking' if self.managed else 'external',
                      'message': 'Checking the configured local model.' if self.managed else 'The selected runtime is managed externally.', 'checked_at': None}
        self.notice = self.directory / 'ai-paused-disk-space.txt'
        self.launch_process = None
        self.launch_log = None
        self.next_launch = 0.0
        self.last_failure = ''

    def status(self):
        with self.lock:
            return dict(self.state)

    def retry(self):
        self.next_launch = 0.0
        self.wake.set()
        return self.status()

    def start(self):
        if self.managed:
            self.thread=threading.Thread(target=self.run, name='folio-local-runtime', daemon=True);self.thread.start()

    def run(self):
        while not self.stop.is_set():
            try:
                self.check()
            except Exception:
                self.publish('error', 'The local AI check could not finish. Folio will check again automatically; source monitoring continues.')
            self.wake.wait(30)
            self.wake.clear()

    def publish(self, status, message):
        with self.lock:
            previous = self.state['status']
            self.state = {'managed': self.managed, 'status': status, 'message': message,
                          'checked_at': dt.datetime.now(dt.timezone.utc).isoformat()}
        if status == 'ready':
            self.notice.unlink(missing_ok=True)
        elif status not in ('disabled', 'external'):
            self.notice.write_text(message, encoding='utf-8')
        if status != 'external':
            self.store.source('local-ai', 'Local AI runtime', 'ok' if status == 'ready' else 'paused', message, status == 'ready')
        if status == 'ready' and previous != 'ready' and self.on_ready:
            self.on_ready()

    def model_config(self):
        path = self.directory / 'local-ai.json'
        if path.stat().st_size > 32768:
            raise ValueError('Oversized model configuration')
        value = json.loads(path.read_text(encoding='utf-8-sig'))
        model = Path(value['model_path'])
        size = value['expected_bytes']
        context = value['context_size']
        reserve = value.get('minimum_free_disk_gb', 1)
        if (not model.is_absolute() or '"' in str(model) or '\x00' in str(model)
                or not re.fullmatch(r'[A-Za-z0-9._:-]{1,100}', value['alias'])
                or type(size) is not int or size < 1024 * 1024
                or type(context) is not int or not 4096 <= context <= 16384
                or type(reserve) not in (int, float) or not 1 <= reserve <= 20):
            raise ValueError('Invalid model configuration')
        return model, value['alias'], size

    def probe(self, alias):
        try:
            data = ai.call('http://127.0.0.1:1235/v1/models', timeout=2)
            return alias in [item.get('id') for item in data.get('data', [])], True
        except Exception:
            try:
                with socket.create_connection(('127.0.0.1', 1235), timeout=1):
                    return False, True
            except OSError:
                return False, False

    def reap_launch(self):
        if self.launch_process is None or self.launch_process.poll() is None:
            return
        if self.launch_log:
            self.launch_log.close()
        self.launch_process = None
        self.launch_log = None
        try:
            self.last_failure = self.notice.read_text(encoding='utf-8-sig')[:3000].strip()
        except OSError:
            self.last_failure = ''

    def check(self):
        if not self.managed:
            return
        self.reap_launch()
        selected = self.config()
        if not selected.get('enabled') or selected.get('node') != 'local':
            self.publish('disabled', 'Automatic local model loading follows the enabled analysis setting on this computer.')
            return
        try:
            model, alias, size = self.model_config()
        except (OSError, ValueError, TypeError, KeyError):
            self.publish('configuration', 'The saved local model configuration is missing or invalid. Choose a valid model file before automatic loading can resume.')
            return
        if selected.get('model') != alias:
            self.publish('configuration', 'The selected analysis model differs from the configured model file. Choose the matching model in AI settings.')
            return
        drive = model.anchor.rstrip('\\/') or 'the model drive'
        try:
            if not model.is_file():
                # A Windows process can keep an already-loaded/mapped model
                # usable after a removable drive is temporarily detached.
                # Continue using that verified configured alias; never try to
                # start another server without the actual weight file.
                ready, _ = self.probe(alias)
                if ready:
                    self.publish('ready', f'The configured model is already loaded and responding. Its weight file is unavailable on {drive}; reconnect the drive before restarting the model server.')
                    return
                self.publish('waiting_drive', f'Waiting for the configured model on {drive}. Connect the model drive; Folio checks every 30 seconds and resumes automatically when ready.')
                return
            with model.open('rb') as stream:
                valid = model.stat().st_size == size and stream.read(4) == b'GGUF'
        except OSError:
            valid = False
        if not valid:
            self.publish('invalid_model', 'The configured model file is unreadable or incomplete. Folio will check again automatically; repair or reconnect the original file.')
            return
        ready, occupied = self.probe(alias)
        if ready:
            self.publish('ready', f'The configured local model is ready. News, earnings and other queued source reviews can resume from {drive}.')
            return
        if self.launch_process is not None:
            self.publish('starting', 'The local model launcher is still running. Folio is waiting for readiness and will reuse this startup attempt.')
            return
        if occupied:
            self.publish('port_busy', 'The local AI port is responding without the selected model. It may still be loading or belong to another model; Folio will check again without starting a duplicate.')
            return
        script = self.root / 'scripts' / 'Open-Folio-Windows.ps1'
        if not script.is_file() or not any((self.root / 'runtime' / 'llamacpp').rglob('llama-server.exe')):
            self.publish('runtime_missing', 'The installed local inference runtime or launcher is missing. Restore the Folio runtime; the configured model remains on its original drive.')
            return
        if time.monotonic() < self.next_launch:
            message = self.last_failure if self.last_failure and not self.last_failure.startswith('Starting') else 'Local AI is waiting for the next resource check.'
            self.publish('waiting_retry', message + ' Folio will retry automatically.')
            return
        self.next_launch = time.monotonic() + 120
        self.publish('starting', f'Starting the configured local model from {drive}. Your saved analysis queue will resume when it becomes ready.')
        self.launch_log = (self.directory / 'local-runtime-launch.log').open('w', encoding='utf-8')
        try:
            self.launch_process = subprocess.Popen([
                'powershell.exe', '-NoLogo', '-NoProfile', '-NonInteractive', '-WindowStyle', 'Hidden',
                '-ExecutionPolicy', 'Bypass', '-File', str(script), '-ModelOnly', '-NoBrowser', '-SkipAutoStartSetup', '-DataDirectory', str(self.directory),
            ], cwd=self.root, stdin=subprocess.DEVNULL, stdout=self.launch_log, stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except Exception:
            self.launch_log.close()
            self.launch_log = None
            self.last_failure = 'The configured local model launcher could not start.'
            self.publish('error', self.last_failure + ' Folio will retry automatically.')
