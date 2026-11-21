import os
from pathlib import Path
import subprocess
import sys
import tempfile
import uuid

node = os.environ.get("WORKSPACE_NODE", "pve2")
if node not in ("pve", "pve2"):
    raise ValueError("Invalid workspace node")

workspace = str(uuid.UUID(os.environ["WORKSPACE_ID"]))
target = f"/var/lib/coder-snippets/snippets/{workspace}.yaml"
with tempfile.TemporaryDirectory() as directory:
    source = Path(directory) / "cloud-init.yaml"
    if sys.argv[1] == "up":
        source.write_text(os.environ["CLOUD_CONFIG"])
        source.chmod(0o600)
        batch = f"put {source} {target}\nchmod 600 {target}\n"
    elif sys.argv[1] == "down":
        batch = f"-rm {target}\n"
    else:
        raise ValueError("Invalid snippet operation")
    subprocess.run([
        "sftp", "-b", "-", "-i", "/etc/coder.d/proxmox/snippets", "-o", "BatchMode=yes",
        "-o", "StrictHostKeyChecking=yes", "-o", "UserKnownHostsFile=/etc/coder.d/proxmox/known_hosts",
        "-o", "ConnectTimeout=10", "coder-snippets@" + ("pve2.lan" if node == "pve2" else "10.0.10.12"),
    ], input=batch, text=True, check=True)
