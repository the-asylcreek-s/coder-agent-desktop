"""Do not publish unrelated local files with the Home Manager profile."""
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/export-home-manager.py'


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.source = self.root / 'profile'
        self.source.mkdir()
        subprocess.run(['git', 'init', '-q', '-b', 'agent-desktop', str(self.source)], check=True)
        self.config = self.source / 'dots/ghostty/config'
        self.config.parent.mkdir(parents=True)
        self.config.write_text('tracked')
        subprocess.run(['git', '-C', str(self.source), 'add', '.'], check=True)
        self.config.write_text('local edit')
        alias = self.source / 'shell/zsh/aliases.nix'
        alias.parent.mkdir(parents=True)
        alias.write_text('{}')
        scripts = self.root / 'bundle/scripts'
        scripts.mkdir(parents=True)
        self.script = scripts / SCRIPT.name
        shutil.copy2(SCRIPT, self.script)

    def export(self):
        return subprocess.run(['python3', str(self.script), str(self.source)], capture_output=True, text=True)

    def test_excludes_untracked_files_but_keeps_edits_and_explicit_linux_aliases(self):
        (self.config.parent / 'local-token.json').write_text('private')
        self.assertEqual(self.export().returncode, 0)
        with tarfile.open(self.root / 'bundle/home-manager.tar.gz') as archive:
            self.assertEqual(set(archive.getnames()), {'dots/ghostty/config', 'shell/zsh/aliases.nix'})
            self.assertEqual(archive.extractfile('dots/ghostty/config').read(), b'local edit')

    def test_refuses_tracked_symlink(self):
        self.config.unlink()
        self.config.symlink_to(self.root / 'outside')
        self.assertNotEqual(self.export().returncode, 0)

    def test_refuses_files_under_symlinked_directory(self):
        self.config.unlink()
        self.config.parent.rmdir()
        outside = self.root / 'outside'
        outside.mkdir()
        (outside / 'config').write_text('private')
        self.config.parent.symlink_to(outside, target_is_directory=True)
        self.assertNotEqual(self.export().returncode, 0)
