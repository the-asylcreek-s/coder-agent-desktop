"""Exercise the API boundary without contacting Proxmox or printing credentials."""
import io
import json
import os
from pathlib import Path
import runpy
import unittest
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/power.py'

class PowerTests(unittest.TestCase):
    def run_power(self, action, answers):
        calls = []
        def open_request(request, timeout):
            calls.append((request.full_url, json.loads(request.data) if request.data else None))
            return io.BytesIO(json.dumps({'data': answers.pop(0)}).encode())
        env = {'PROXMOX_VE_ENDPOINT': 'https://pve.invalid:8006', 'PROXMOX_VE_API_TOKEN': 'test',
               'WORKSPACE_AGENT_TOKEN': 'agent-test', 'WORKSPACE_AGENT_SCRIPT': '#!/bin/sh\n',
               'WORKSPACE_SERVICE_ENV': json.dumps({'CLIPROXY_API_KEY': 'test'})}
        with patch.dict(os.environ, env), patch('sys.argv', ['power.py', '13001', action]), \
             patch('urllib.request.urlopen', side_effect=open_request), patch('builtins.print'):
            runpy.run_path(str(SCRIPT), run_name='__main__')
        self.assertEqual(answers, [])
        self.assertTrue(all('/nodes/pve/' in url for url, _ in calls))
        return calls

    def test_stop_requests_graceful_shutdown_without_force(self):
        calls = self.run_power('stop', [{'status': 'running'}, 'task',
            {'status': 'stopped', 'exitstatus': 'OK'}, {'status': 'stopped'}])
        self.assertEqual(calls[1][1], {'timeout': 120, 'forceStop': 0})

    def test_already_stopped_is_idempotent(self):
        self.assertEqual(len(self.run_power('stop', [{'status': 'stopped'}])), 1)

    def test_start_refreshes_credentials_via_guest_agent(self):
        calls = self.run_power('start', [{'status': 'running'}, {'pid': 42},
                                        {'exited': True, 'exitcode': 0}])
        command = calls[1][1]
        compile(command['command'][2], 'guest-refresh', 'exec')
        self.assertEqual(json.loads(command['input-data'])['service_env']['CLIPROXY_API_KEY'], 'test')
        self.assertIn('/agent/exec', calls[1][0])

    def test_guest_failure_fails_the_build(self):
        with self.assertRaisesRegex(RuntimeError, 'Agent refresh failed'):
            self.run_power('start', [{'status': 'running'}, {'pid': 42},
                                    {'exited': True, 'exitcode': 1, 'err-data': 'setup failed'}])

    def execute_refresh(self, root, cloud_status, recovered=False, values=None, running=None, fail_restart=False):
        calls = self.run_power('start', [{'status': 'running'}, {'pid': 42}, {'exited': True, 'exitcode': 0}])
        code = calls[1][1]['command'][2]
        for original, target in [('/home/coder', root / 'home'),
                                 ('/var/lib/agent-desktop/setup-complete', root / 'setup-complete'),
                                 ('/etc/coder-agent.env', root / 'coder-agent.env'),
                                 ('/opt/agent-desktop/agent.sh', root / 'agent.sh'),
                                 ('/proc/', str(root / 'proc') + '/')]:
            code = code.replace(original, str(target))
        if recovered:
            (root / 'setup-complete').touch()
        data = {'service_env': values or {'KEY': 'value'}, 'token': 'dummy', 'script': '#!/bin/sh'}
        if running is not None:
            unit = root / 'home/.config/systemd/user/t3code.service'
            unit.parent.mkdir(parents=True, exist_ok=True)
            unit.touch()
            proc = root / 'proc/42/environ'
            proc.parent.mkdir(parents=True, exist_ok=True)
            proc.write_bytes(b'\0'.join(k.encode() + b'=' + v.encode() for k, v in running.items()))

        def run(command, **kwargs):
            if fail_restart and command[-2:] == ['restart', 't3code.service']:
                raise RuntimeError('restart failed')
            return SimpleNamespace(returncode=cloud_status)

        with patch('sys.stdin', io.StringIO(json.dumps(data))), \
             patch('pwd.getpwnam', return_value=SimpleNamespace(pw_uid=1000, pw_gid=1000)), \
             patch('subprocess.run', side_effect=run) as commands, \
             patch('subprocess.check_output', return_value='42'), \
             patch('os.chown'), patch('os.umask'):
            exec(compile(code, 'guest-refresh', 'exec'), {})
        return [call.args[0] for call in commands.call_args_list]

    def test_failed_cloud_init_requires_completed_manual_setup(self):
        for status in (1, 2):
            with self.subTest(status=status), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                with self.assertRaisesRegex(RuntimeError, 'Cloud-init failed'):
                    self.execute_refresh(root, status)
                self.assertFalse((root / 'coder-agent.env').exists())
                self.execute_refresh(root, status, recovered=True)
                self.assertTrue((root / 'coder-agent.env').exists())

    def test_refresh_preserves_multiline_unicode_and_quoting(self):
        value = ' line one\nline two "quotes" \\ $HOME `literal` café\t '
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.execute_refresh(root, 0, values={'KEY': value})
            content = (root / 'home/.t3/service.env').read_text()
            self.assertEqual(content, 'KEY=" line one\nline two \\"quotes\\" \\\\ $HOME `literal` café\t "\n')

    def test_removing_managed_key_restarts_t3_and_survives_failed_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            old = {'KEY': 'value', 'OLD_TOKEN': 'old\nmultiline "value"'}
            self.execute_refresh(root, 0, values=old)
            with self.assertRaisesRegex(RuntimeError, 'restart failed'):
                self.execute_refresh(root, 0, values={'KEY': 'value'}, running=old, fail_restart=True)
            shell = root / 'home/.config/agents/secrets.env'
            self.assertIn('OLD_TOKEN', shell.read_text())
            commands = self.execute_refresh(root, 0, values={'KEY': 'value'}, running=old)
            self.assertTrue(any(c[-2:] == ['restart', 't3code.service'] for c in commands))
            self.assertNotIn('OLD_TOKEN', shell.read_text())
            commands = self.execute_refresh(root, 0, values={'KEY': 'value'}, running={'KEY': 'value'})
            self.assertFalse(any(c[-2:] == ['restart', 't3code.service'] for c in commands))

    def test_partial_environment_from_old_writer_is_repaired(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.execute_refresh(root, 0, values={'KEY': 'value', 'OLD_TOKEN': 'old'})
            service = root / 'home/.t3/service.env'
            service.write_text('KEY="interrupted')
            commands = self.execute_refresh(root, 0, values={'KEY': 'value'}, running={'KEY': 'value', 'OLD_TOKEN': 'old'})
            self.assertTrue(any(c[-2:] == ['restart', 't3code.service'] for c in commands))
            self.assertEqual(service.read_text(), 'KEY="value"\n')
            self.assertNotIn('OLD_TOKEN', (root / 'home/.config/agents/secrets.env').read_text())

    def test_failed_atomic_replace_keeps_previous_file_and_cleans_temporary(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.execute_refresh(root, 0, values={'KEY': 'old'})
            service = root / 'home/.t3/service.env'
            with patch('os.replace', side_effect=OSError('interrupted replace')):
                with self.assertRaisesRegex(OSError, 'interrupted replace'):
                    self.execute_refresh(root, 0, values={'KEY': 'new'})
            self.assertEqual(service.read_text(), 'KEY="old"\n')
            self.assertEqual(list(service.parent.glob('service.env.*')), [])
            self.execute_refresh(root, 0, values={'KEY': 'new'})
            self.assertEqual(service.read_text(), 'KEY="new"\n')
            self.assertEqual(service.stat().st_mode & 0o777, 0o600)
            self.assertEqual((root / 'home/.config/agents/secrets.env').stat().st_mode & 0o777, 0o600)

if __name__ == '__main__':
    unittest.main()
