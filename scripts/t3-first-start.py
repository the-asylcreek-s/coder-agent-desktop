"""Install the T3 service once and replay its original startup pairing output."""
import json
import os
from pathlib import Path
import subprocess
import time


def ensure_service(home):
    unit = home / '.config/systemd/user/t3code.service'
    if unit.is_symlink() and str(unit.resolve()).startswith('/nix/store/'):
        raise RuntimeError('Apply the updated Home Manager coder profile first; it must release t3code.service before T3 can own it.')
    if not (home / '.t3/service.env').is_file():
        raise RuntimeError('T3 workspace environment is missing. Apply the updated Coder template first.')

    cli = home / '.local/bin/t3'
    if not cli.is_file():
        print('Installing the configured T3 nightly...', flush=True)
        installer = subprocess.check_output(['curl', '--fail', '--silent', '--show-error', '--location',
                                             'https://raw.githubusercontent.com/pingdotgg/t3code/main/scripts/install.sh'])
        environment = dict(os.environ)
        environment["T3CODE_VERSION"] = os.environ["T3CODE_BOOTSTRAP_VERSION"]
        environment.update(T3CODE_CHANNEL='nightly', T3CODE_HOME=str(home / '.t3'),
                           T3CODE_INSTALL_BIN_DIR=str(home / '.local/bin'))
        subprocess.run(['sh'], input=installer, env=environment, check=True)
    # Repair incomplete setup using the installed CLI, never a new nightly on restart.
    subprocess.run(['systemctl', '--user', 'daemon-reload'], check=True)
    subprocess.run([str(cli), 'service', 'install'], check=True)
    subprocess.run(['systemctl', '--user', 'enable', '--now', 't3code.service'], check=True)


def is_startup_presentation(output):
    if 'T3 Code server is ready.' not in output:
        return False
    return ('Pairing URL:' in output and 'App link:' in output) or 't3 pair' in output


def capture(path, attempts=600, delay=1):
    if path.exists():
        return path.read_text()
    previous = None
    for _ in range(attempts):
        journal = subprocess.check_output([
            'journalctl', '--user', '-u', 't3code.service', '-b', '-o', 'json', '--no-pager',
        ], text=True)
        entries = [json.loads(line) for line in journal.splitlines() if line.startswith('{')]
        invocations = {}
        for entry in entries:
            invocation = entry.get('_SYSTEMD_INVOCATION_ID')
            if invocation:
                invocations.setdefault(invocation, []).append(str(entry.get('MESSAGE', '')))
        # Early service attempts can fail while T3 is being installed.
        # Select the first emitted startup presentation, not the first service attempt.
        output = next((text for text in ('\n'.join(messages) for messages in invocations.values())
                       if is_startup_presentation(text)), '')
        # Wait for the complete startup presentation (pairing instructions or legacy QR output) to settle.
        if output and output == previous:
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_suffix('.tmp')
            descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(descriptor, 'w') as stream:
                os.fchmod(stream.fileno(), 0o600)
                stream.write(output + '\n')
            temporary.replace(path)
            return output + '\n'
        previous = output
        time.sleep(delay)
    raise RuntimeError('First T3 startup pairing output was not found in the user journal. No new pairing token was generated.')


def main():
    path = Path.home() / '.local/state/coder/t3-first-start.log'
    try:
        ensure_service(Path.home())
        print(capture(path), end='', flush=True)
    except (RuntimeError, OSError, subprocess.SubprocessError) as error:
        print(str(error), flush=True)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
