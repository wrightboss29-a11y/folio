import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from backend.local_runtime import LocalRuntime
from backend.research.engine import Research
from backend.store import Store


class LocalRuntimeCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.data = self.root / 'data'
        self.data.mkdir()
        self.model = self.root / 'model.gguf'
        self.model.write_bytes(b'GGUF' + b'\0' * (1024 * 1024 - 4))
        self.saved = {'model_path': str(self.model), 'alias': 'local:test', 'expected_bytes': 1024 * 1024,
                      'context_size': 8192, 'minimum_free_disk_gb': 1}
        self.config_file = self.data / 'local-ai.json'
        self.write_config()
        (self.root / 'scripts').mkdir()
        (self.root / 'scripts' / 'Open-Folio-Windows.ps1').write_text('# fixture launcher')
        runtime = self.root / 'runtime' / 'llamacpp'
        runtime.mkdir(parents=True)
        (runtime / 'llama-server.exe').write_bytes(b'fixture')
        self.selected = {'enabled': True, 'node': 'local', 'model': 'local:test'}
        self.on_ready = Mock()
        self.manager = LocalRuntime(self.root, self.data, Mock(), lambda: self.selected, self.on_ready, managed=True)
        self.addCleanup(self.close_log)
        probe = patch.object(self.manager, 'probe', return_value=(False, False))
        self.probe = probe.start()
        self.addCleanup(probe.stop)
        launch = patch('backend.local_runtime.subprocess.Popen')
        self.launch = launch.start()
        self.launch.return_value.poll.return_value = None
        self.addCleanup(launch.stop)

    def write_config(self):
        self.config_file.write_text(json.dumps(self.saved), encoding='utf-8')

    def close_log(self):
        if self.manager.launch_log:
            self.manager.launch_log.close()

    def test_missing_drive_waits_then_reconnect_starts_once_and_ready_wakes_queue(self):
        weights = self.model.read_bytes()
        self.model.unlink()
        self.manager.check()
        self.assertEqual(self.manager.status()['status'], 'waiting_drive')
        self.launch.assert_not_called()
        self.probe.assert_called_once_with('local:test')
        self.probe.reset_mock()
        self.model.write_bytes(weights)
        self.manager.check()
        self.assertEqual(self.manager.status()['status'], 'starting')
        command = self.launch.call_args.args[0]
        self.assertIn('-ModelOnly', command)
        self.assertEqual(command[-2], '-DataDirectory')
        self.assertEqual(Path(command[-1]).resolve(), self.data.resolve())
        self.assertNotIn(str(self.model), command)  # The fixed launcher reads the saved config.
        self.probe.return_value = (True, True)
        self.manager.check()
        self.manager.check()
        self.assertEqual(self.manager.status()['status'], 'ready')
        self.assertFalse(self.manager.notice.exists())
        self.on_ready.assert_called_once()
        self.assertEqual(json.loads(self.config_file.read_text()), self.saved)
        self.assertEqual(self.launch.call_count, 1)

    def test_live_startup_handle_is_not_restarted_after_elapsed_time_or_retry(self):
        self.manager.check()
        self.manager.retry()
        with patch('backend.local_runtime.time.monotonic', return_value=10**12):
            self.manager.check()
        self.assertEqual(self.manager.status()['status'], 'starting')
        self.assertEqual(self.launch.call_count, 1)
        self.launch.return_value.poll.assert_called()

    def test_matching_server_is_reused_and_a_different_or_loading_server_is_left_alone(self):
        self.probe.return_value = (False, True)
        self.manager.check()
        self.assertEqual(self.manager.status()['status'], 'port_busy')
        self.launch.assert_not_called()
        self.probe.return_value = (True, True)
        self.manager.check()
        self.assertEqual(self.manager.status()['status'], 'ready')
        self.launch.assert_not_called()

    def test_model_probe_requires_the_selected_alias_and_recognizes_an_occupied_port(self):
        with patch('backend.local_runtime.ai.call', return_value={'data': [{'id': 'other:model'}]}), patch('backend.local_runtime.socket.create_connection') as connection:
            self.assertEqual(LocalRuntime.probe(self.manager, 'local:test'), (False, True))
            connection.assert_not_called()
        with patch('backend.local_runtime.ai.call', return_value={'data': [{'id': 'local:test'}]}):
            self.assertEqual(LocalRuntime.probe(self.manager, 'local:test'), (True, True))

    def test_model_probe_distinguishes_a_loading_server_from_a_closed_port(self):
        with patch('backend.local_runtime.ai.call', side_effect=OSError('Loading')), patch('backend.local_runtime.socket.create_connection'):
            self.assertEqual(LocalRuntime.probe(self.manager, 'local:test'), (False, True))
        with patch('backend.local_runtime.ai.call', side_effect=OSError('Offline')), patch('backend.local_runtime.socket.create_connection', side_effect=OSError('Refused')):
            self.assertEqual(LocalRuntime.probe(self.manager, 'local:test'), (False, False))

    def test_disabled_analysis_remote_worker_and_unmanaged_mode_never_start_a_model(self):
        self.selected['enabled'] = False
        self.manager.check()
        self.selected.update(enabled=True, node='other-pc')
        self.manager.check()
        self.selected['node'] = 'local'
        self.manager.managed = False
        self.manager.check()
        self.launch.assert_not_called()
        self.probe.assert_not_called()

    def test_missing_configuration_and_alias_mismatch_do_not_choose_a_fallback(self):
        self.config_file.unlink()
        self.manager.check()
        self.assertEqual(self.manager.status()['status'], 'configuration')
        self.write_config()
        self.selected['model'] = 'other:model'
        self.manager.check()
        self.assertEqual(self.manager.status()['status'], 'configuration')
        self.launch.assert_not_called()

    def test_invalid_configuration_or_incomplete_weights_never_launch(self):
        for field, value in [('context_size', 1024), ('expected_bytes', True), ('minimum_free_disk_gb', 0.5),
                             ('minimum_free_disk_gb', float('nan')), ('alias', 'test;run-command'), ('model_path', 'relative.gguf')]:
            with self.subTest(field=field, value=value):
                values = {**self.saved, field: value}
                self.config_file.write_text(json.dumps(values))
                self.manager.check()
                self.assertEqual(self.manager.status()['status'], 'configuration')
        self.write_config()
        self.model.write_bytes(b'GGUFpartial')
        self.manager.check()
        self.assertEqual(self.manager.status()['status'], 'invalid_model')
        self.launch.assert_not_called()

    def test_missing_launcher_does_not_try_an_alternate_command(self):
        (self.root / 'scripts' / 'Open-Folio-Windows.ps1').unlink()
        self.manager.check()
        self.assertEqual(self.manager.status()['status'], 'runtime_missing')
        self.launch.assert_not_called()

    def test_finished_resource_check_is_reaped_and_retried_after_explicit_check(self):
        self.manager.check()
        self.manager.notice.write_text('Only 3 GB of memory is available.')
        self.launch.return_value.poll.return_value = 0
        self.manager.check()
        self.assertEqual(self.manager.status()['status'], 'waiting_retry')
        self.assertIn('3 GB', self.manager.status()['message'])
        self.assertIsNone(self.manager.launch_log)
        self.assertEqual(self.launch.call_count, 1)
        self.manager.retry()
        self.manager.check()
        self.assertEqual(self.launch.call_count, 2)

    def test_launch_failure_closes_log_and_keeps_a_retryable_state(self):
        self.launch.side_effect = OSError('Unavailable process launcher')
        self.manager.check()
        self.assertEqual(self.manager.status()['status'], 'error')
        self.assertIsNone(self.manager.launch_log)
        self.assertIsNone(self.manager.launch_process)

    def test_managed_waiting_state_keeps_research_jobs_queued_even_if_api_was_ready(self):
        store = Store(self.data / 'research.sqlite3')
        research = Research(store)
        research.save_config({'enabled': True, 'model': 'local:test'})
        research.enqueue('Saved source', [{'id': 's', 'text': 'Source evidence.'}], 'Review this source.')
        research.local_runtime = self.manager
        self.model.unlink()
        self.manager.check()
        research.model_status = {'status': 'ready', 'models': ['local:test']}
        with patch('backend.research.ai.analyze') as inference, patch('backend.research.ai.model_names') as discovery:
            research.process_one()
            inference.assert_not_called()
            discovery.assert_not_called()
        self.assertEqual(store.rows('SELECT status FROM research_jobs')[0]['status'], 'queued')
        self.assertEqual(research.model_status['status'], 'offline')
        research.post('runtime/retry', {})
        self.assertTrue(self.manager.wake.is_set())


class LauncherCase(unittest.TestCase):
    @unittest.skipUnless(os.name == 'nt', 'Windows model-only launcher')
    def test_model_only_uses_exact_data_directory_without_creating_a_second_monitor(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            config = {'model_path': str(directory / 'absent.gguf'), 'alias': 'fixture:model',
                      'expected_bytes': 1024 * 1024, 'context_size': 8192, 'minimum_free_disk_gb': 1}
            (directory / 'local-ai.json').write_text(json.dumps(config))
            result = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-WindowStyle', 'Hidden', '-ExecutionPolicy', 'Bypass',
                                     '-File', str(root / 'scripts' / 'Open-Folio-Windows.ps1'), '-ModelOnly',
                                     '-DataDirectory', str(directory)], capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr.decode(errors='replace'))
            self.assertTrue((directory / 'ai-paused-disk-space.txt').is_file())
            self.assertFalse((directory / 'folio.sqlite3').exists())
            self.assertFalse((directory / 'access-key.txt').exists())
            self.assertFalse((directory / 'service-out.log').exists())


if __name__ == '__main__':
    unittest.main()
