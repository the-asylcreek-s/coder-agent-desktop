"""Guard the launcher ownership and initial-version contract."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

source = Path(__file__).resolve().parents[1] / 'scripts/t3-first-start.py'
spec = importlib.util.spec_from_file_location('t3_bootstrap', source)
bootstrap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bootstrap)

class BootstrapTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.home = Path(self.directory.name)
        (self.home / '.t3').mkdir()
        (self.home / '.t3/service.env').touch()

    def test_existing_cli_is_preserved_without_installer_or_release_lookup(self):
        cli = self.home / '.local/bin/t3'
        cli.parent.mkdir(parents=True)
        cli.touch()
        with patch.object(bootstrap.subprocess, 'check_output') as download, \
             patch.object(bootstrap.subprocess, 'run'):
            bootstrap.ensure_service(self.home)
        download.assert_not_called()

    def test_initial_version_is_passed_only_to_installer(self):
        with patch.dict(os.environ, {'T3CODE_BOOTSTRAP_VERSION': '0.1.10-nightly.test'}, clear=True), \
             patch.object(bootstrap.subprocess, 'check_output', return_value=b'installer'), \
             patch.object(bootstrap.subprocess, 'run') as run:
            bootstrap.ensure_service(self.home)
            install = next(call for call in run.call_args_list if call.args[0] == ['sh'])
            self.assertEqual(install.kwargs['env']['T3CODE_VERSION'], '0.1.10-nightly.test')
            self.assertNotIn('T3CODE_VERSION', os.environ)

    def test_home_manager_owned_main_unit_is_refused(self):
        unit = self.home / '.config/systemd/user/t3code.service'
        unit.parent.mkdir(parents=True)
        unit.symlink_to('/nix/store/test/t3code.service')
        with self.assertRaisesRegex(RuntimeError, 'release t3code.service'):
            bootstrap.ensure_service(self.home)

    def test_captures_current_t3_pair_instructions_and_legacy_presentation(self):
        pair_log = '\n'.join(
            json.dumps({'_SYSTEMD_INVOCATION_ID': 'ready', 'MESSAGE': line})
            for line in (
                'T3 Code server is ready.',
                'Connection string: http://10.0.100.108:3773',
                'Run `t3 pair` on this machine to connect a device.',
            )
        )
        cache = self.home / 'state/t3-first-start.log'
        with patch.object(bootstrap.subprocess, 'check_output', return_value=pair_log):
            output = bootstrap.capture(cache, attempts=2, delay=0)
        self.assertIn('Run `t3 pair` on this machine to connect a device.', output)
        self.assertEqual(cache.stat().st_mode & 0o777, 0o600)

if __name__ == '__main__':
    unittest.main()
