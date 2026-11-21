import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

node = "pve"
vmid = int(sys.argv[1])
action = sys.argv[2]
if not 13000 <= vmid <= 13999 or action not in ("start", "stop"):
    raise ValueError("Invalid VM or power action")
endpoint = os.environ["PROXMOX_VE_ENDPOINT"].rstrip("/") + "/api2/json"


def api(path, data=None):
    body = None if data is None else json.dumps(data).encode()
    request = urllib.request.Request(endpoint + path, data=body, headers={"Authorization": "PVEAPIToken=" + os.environ["PROXMOX_VE_API_TOKEN"], "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)["data"]


path = f"/nodes/{node}/qemu/{vmid}/status"
status = api(path + "/current")["status"]
target = "running" if action == "start" else "stopped"
if status != target:
    operation = "start" if action == "start" else "shutdown"
    args = {} if action == "start" else {"timeout": 120, "forceStop": 0}
    task = api(path + "/" + operation, args)
    for _ in range(90):
        result = api(f"/nodes/{node}/tasks/" + urllib.parse.quote(task, safe="") + "/status")
        if result["status"] == "stopped":
            if result.get("exitstatus") != "OK":
                raise RuntimeError(result.get("exitstatus", "Power task failed"))
            break
        time.sleep(2)
    else:
        raise TimeoutError("VM power transition timed out")
    if api(path + "/current")["status"] != target:
        raise RuntimeError("VM did not reach requested power state")
print(f"VM {vmid}: {target}")

if action == "start":
    refresh = """import json, os, pathlib, pwd, shlex, subprocess, sys, tempfile
data = json.load(sys.stdin)
setup = subprocess.run(['cloud-init', 'status', '--wait'], stdout=subprocess.DEVNULL)
if setup.returncode and not pathlib.Path('/var/lib/agent-desktop/setup-complete').is_file():
    raise RuntimeError('Cloud-init failed; repair setup and rerun /opt/agent-desktop/setup.sh')
os.umask(0o077)
user = pwd.getpwnam('coder')
path = pathlib.Path('/home/coder/.t3/service.env')
path.parent.mkdir(parents=True, exist_ok=True)
secrets = pathlib.Path('/home/coder/.config/agents/secrets.env')
previous_keys = set()
repair_environment = False
for managed in (path, secrets):
    if managed.exists():
        try:
            previous_keys.update(entry.split('=', 1)[0] for entry in shlex.split(managed.read_text()) if '=' in entry)
        except ValueError:
            repair_environment = True

def replace_private(destination, content):
    fd, temporary = tempfile.mkstemp(prefix=destination.name + '.', dir=destination.parent)
    try:
        with os.fdopen(fd, 'w') as output:
            output.write(content)
        os.chown(temporary, user.pw_uid, user.pw_gid)
        os.replace(temporary, destination)
    finally:
        pathlib.Path(temporary).unlink(missing_ok=True)

quote = lambda value: chr(34) + value.replace(chr(92), chr(92) * 2).replace(chr(34), chr(92) + chr(34)) + chr(34)
replace_private(path, ''.join(key + '=' + quote(value) + chr(10) for key, value in data['service_env'].items()))
secrets.parent.mkdir(parents=True, exist_ok=True)
control = ['runuser', '-u', 'coder', '--', 'env', 'XDG_RUNTIME_DIR=/run/user/' + str(user.pw_uid), 'DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/' + str(user.pw_uid) + '/bus', 'systemctl', '--user']
unit = pathlib.Path('/home/coder/.config/systemd/user/t3code.service')
if unit.exists():
    if unit.is_symlink() and str(unit.resolve()).startswith('/nix/store/'):
        raise RuntimeError('T3 must own its main service unit')
    pid = subprocess.check_output(control + ['show', 't3code.service', '--property=MainPID', '--value'], text=True).strip()
    try:
        running = dict(entry.split(b'=', 1) for entry in pathlib.Path('/proc/' + pid + '/environ').read_bytes().split(bytes([0])) if b'=' in entry)
    except FileNotFoundError:
        running = {}
    removed = previous_keys - data['service_env'].keys()
    if repair_environment or any(running.get(key.encode()) != value.encode() for key, value in data['service_env'].items()) or any(key.encode() in running for key in removed):
        subprocess.run(control + ['restart', 't3code.service'], check=True)
# Retain old shell keys until T3 accepts the update so failed restarts can retry removals.
replace_private(secrets, ''.join('export ' + key + '=' + shlex.quote(value) + chr(10) for key, value in data['service_env'].items()))
pathlib.Path('/etc/coder-agent.env').write_text('CODER_AGENT_TOKEN=' + data['token'] + chr(10))
pathlib.Path('/opt/agent-desktop/agent.sh').write_text(data['script'])
subprocess.run(['systemctl', 'restart', 'coder-agent'], check=True)
"""
    payload = json.dumps({"service_env": json.loads(os.environ["WORKSPACE_SERVICE_ENV"]), "token": os.environ["WORKSPACE_AGENT_TOKEN"], "script": os.environ["WORKSPACE_AGENT_SCRIPT"]})
    for attempt in range(900):
        try:
            process = api(f"/nodes/{node}/qemu/{vmid}/agent/exec", {"command": ["python3", "-c", refresh], "input-data": payload})
            break
        except urllib.error.HTTPError as error:
            if error.code != 500 or attempt == 899:
                raise
            time.sleep(2)
    for _ in range(540):
        result = api(f'/nodes/{node}/qemu/{vmid}/agent/exec-status?pid={process["pid"]}')
        if result.get("exited"):
            if result.get("exitcode", 0) != 0:
                raise RuntimeError("Agent refresh failed: " + result.get("err-data", "unknown error"))
            break
        time.sleep(10)
    else:
        raise TimeoutError("Agent refresh timed out")
    print("Coder agent authentication refreshed")
