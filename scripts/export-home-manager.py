"""Export the Linux profile without Git metadata, ignored files or local secrets."""
from pathlib import Path
import subprocess
import sys
import tarfile

source = Path(sys.argv[1]).expanduser().resolve()
root = Path(__file__).resolve().parent.parent
paths = ["flake.nix", "flake.lock", "home.nix", "shell", "dots/oh-my-posh", "dots/ghostty", "dots/mise", "dots/lazygit", "dots/tmux", "dots/codex/config.toml", "dots/claude/settings.json", "dots/claude/statusline-command.sh"]
branch = subprocess.check_output(["git", "-C", str(source), "branch", "--show-current"], text=True).strip()
if branch != "agent-desktop":
    raise SystemExit("Expected the agent-desktop branch, refusing to export another profile")
with tarfile.open(root / "home-manager.tar.gz", "w:gz") as archive:
    tracked = subprocess.check_output(["git", "-C", str(source), "ls-files", "-z", "--", *paths]).decode().split("\0")
    # This Linux-only source is intentionally uncommitted in the profile worktree.
    names = set(filter(None, tracked)) | {"shell/zsh/aliases.nix"}
    for name in sorted(names):
        file = source / name
        if file.is_symlink() or not file.resolve().is_relative_to(source) or file.name.startswith(".env"):
            raise SystemExit(f"Refusing unexpected profile file: {name}")
        if file.is_file():
            archive.add(file, arcname=name, recursive=False)
print(root / "home-manager.tar.gz")
