import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location('folio_mac_launcher', Path(__file__).resolve().parents[1] / 'scripts' / 'open_folio_mac.py')
launcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(launcher)


class MacLauncherTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.argv = ['open_folio_mac.py', '--data-dir', self.temp.name]

    def test_reuses_running_monitor_without_starting_another(self):
        with patch('sys.argv', self.argv), patch.object(launcher, 'healthy', return_value=True), \
             patch.object(launcher.subprocess, 'Popen') as start, patch.object(launcher.webbrowser, 'open') as browser:
            self.assertEqual(launcher.main(), 0)
        start.assert_not_called()
        browser.assert_called_once_with(launcher.URL)

    def test_opens_only_after_new_monitor_is_ready(self):
        process = Mock(); process.poll.return_value = None
        with patch('sys.argv', self.argv), patch.object(launcher, 'healthy', side_effect=[False, True]), \
             patch.object(launcher.subprocess, 'Popen', return_value=process) as start, patch.object(launcher.webbrowser, 'open') as browser:
            self.assertEqual(launcher.main(), 0)
        self.assertEqual(start.call_count, 1)
        self.assertIn(str(Path(self.temp.name).resolve()), start.call_args.args[0])
        browser.assert_called_once_with(launcher.URL)

    def test_failed_monitor_does_not_open_browser_or_retry(self):
        process = Mock(); process.poll.return_value = 1
        with patch('sys.argv', self.argv), patch.object(launcher, 'healthy', return_value=False), \
             patch.object(launcher.subprocess, 'Popen', return_value=process) as start, patch.object(launcher.webbrowser, 'open') as browser:
            self.assertEqual(launcher.main(), 1)
        self.assertEqual(start.call_count, 1)
        browser.assert_not_called()


if __name__ == '__main__':
    unittest.main()
