"""Publish only template sources and set an indefinite workspace lifecycle."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parent.parent
base = int(sys.argv[1])
if not 9010 <= base <= 9099:
    raise SystemExit("Expected clean base ID 9010–9099")
# The provider credentials remain in the provisioner's existing secret files.
# Do not copy them into this upload directory or pass them in shell arguments.
with tempfile.TemporaryDirectory(prefix="agent-desktop-publish-") as directory:
    target = Path(directory)
    for name in ("main.tf", ".terraform.lock.hcl", "README.md", "home-manager.tar.gz"):
        shutil.copy2(root / name, target / name)
    (target / "scripts").mkdir()
    for name in ("setup.sh", "install-littlesnitch.sh", "power.py", "snippet.py", "t3-first-start.py"):
        shutil.copy2(root / "scripts" / name, target / "scripts" / name)
    (target / "config").mkdir()
    shutil.copy2(root / "config" / "Brewfile", target / "config" / "Brewfile")
    (target / "docs").mkdir()
    for name in ("verification.md", "littlesnitch.md"):
        shutil.copy2(root / "docs" / name, target / "docs" / name)
    subprocess.run(["coder", "templates", "push", "agent-desktop", "--directory", str(target),
                    "--variable", f"base_vm_id={base}", "--yes"], check=True)
    subprocess.run(["coder", "templates", "edit", "agent-desktop", "--default-ttl", "0h",
                    "--failure-ttl", "0h", "--dormancy-threshold", "0h",
                    "--dormancy-auto-deletion", "0h", "--autostop-requirement-weekdays", "none",
                    "--private=true", "--yes"], check=True)
