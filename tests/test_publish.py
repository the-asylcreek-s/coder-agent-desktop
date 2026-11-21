"""Check the upload boundary without contacting Coder."""
from pathlib import Path
import runpy
import shutil
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class PublishTests(unittest.TestCase):
    def test_bundle_includes_docs_and_excludes_unrelated_local_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ['main.tf', '.terraform.lock.hcl', 'README.md', 'home-manager.tar.gz']:
                (root / name).touch()
            shutil.copytree(ROOT / 'scripts', root / 'scripts')
            shutil.copytree(ROOT / 'config', root / 'config')
            shutil.copytree(ROOT / 'docs', root / 'docs')
            for folder in ['scripts', 'config', 'docs']:
                (root / folder / 'local-token.json').write_text('private')
            bundles = []

            def run(command, **kwargs):
                if command[:3] == ['coder', 'templates', 'push']:
                    target = Path(command[command.index('--directory') + 1])
                    bundles.append({str(p.relative_to(target)) for p in target.rglob('*') if p.is_file()})

            with patch('sys.argv', ['publish.py', '9010']), patch('subprocess.run', side_effect=run):
                runpy.run_path(str(root / 'scripts/publish.py'), run_name='__main__')
            self.assertEqual(len(bundles), 1)
            self.assertIn('docs/verification.md', bundles[0])
            self.assertIn('docs/littlesnitch.md', bundles[0])
            self.assertIn('scripts/install-littlesnitch.sh', bundles[0])
            self.assertFalse(any('local-token' in p for p in bundles[0]))
