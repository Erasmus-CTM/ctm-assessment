import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from p13_evidence import evidence, inventory, verify_copy


class ExamEvidence(unittest.TestCase):
    def test_changed_inline_code_listed_script_extra_and_missing_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            page, script = root / 'index.html', root / 'app.js'
            page.write_text('<script>let result = 1</script>')
            script.write_text('let grade = 1')
            files = inventory(root)
            verify_copy(root, files)
            for path in (page, script, root / 'extra.js'):
                original = path.read_bytes() if path.exists() else None
                path.write_text('changed')
                with self.assertRaisesRegex(ValueError, path.name):
                    verify_copy(root, files)
                if original is None:
                    path.unlink()
                else:
                    path.write_bytes(original)
            script.unlink()
            with self.assertRaisesRegex(ValueError, 'app.js'):
                verify_copy(root, files)

    def test_source_and_receipt_binding(self):
        refs = {'ctm-libs': 'a'*40, 'pyodide-interaktiv': 'b'*40}
        pins = {k: {'commit': v} for k, v in refs.items()}
        receipt = {'application_refs': refs, 'sha256': 'c'*64}
        args = (pins, receipt, {'index.html': 'd'*64}, 'e'*64)
        self.assertEqual(evidence('f'*40, *args)['components'], refs)
        with self.assertRaises(ValueError):
            evidence('main', *args)
        self.assertEqual(evidence('f'*40, *args)['review_refs'], {})
        pins['ctm-libs']['commit'] = '0'*40
        with self.assertRaisesRegex(ValueError, 'receipt'):
            evidence('f'*40, *args)

    def test_a_review_build_records_the_commits_it_built(self):
        pins = {'ctm-libs': {'commit': 'a'*40}, 'pyodide-interaktiv': {'commit': 'b'*40}, 'math-exercise': {'commit': 'c'*40},
                'ctm-assessment': {'commit': 'main'}}
        receipt = {'application_refs': {'ctm-libs': 'a'*40, 'pyodide-interaktiv': 'b'*40}, 'sha256': 'c'*64}
        built = {'ctm-libs': 'a'*40, 'pyodide-interaktiv': 'b'*40, 'math-exercise': '9'*40, 'ctm-assessment': 'f'*40}
        record = evidence('f'*40, pins, receipt, {'index.html': 'd'*64}, 'e'*64, built)
        self.assertEqual(record['components'], {'ctm-libs': 'a'*40, 'pyodide-interaktiv': 'b'*40, 'math-exercise': '9'*40})
        self.assertEqual(record['review_refs'], {'math-exercise': '9'*40})
        # A built ctm-libs that is not the receipt's fails, even when the pin is.
        with self.assertRaisesRegex(ValueError, 'receipt'):
            evidence('f'*40, pins, receipt, {'index.html': 'd'*64}, 'e'*64, dict(built, **{'ctm-libs': '1'*40}))
        with self.assertRaisesRegex(ValueError, 'no commit for math-exercise'):
            evidence('f'*40, pins, receipt, {'index.html': 'd'*64}, 'e'*64, {k: v for k, v in built.items() if k != 'math-exercise'})

    def test_only_runtime_provenance_may_differ(self):
        from unittest.mock import patch
        import p13_vendor as vendor
        import ctm_assets as assets
        old = {'provenance': {'runtime_sha256': vendor.RUNTIME}, 'files': {'a': 'abc'}}
        raw = assets.json_bytes(old)
        updated = dict(old, provenance={'runtime_sha256': 'b'*64})
        with patch.object(vendor, 'APPROVED', assets.digest(raw)):
            self.assertEqual(vendor.approved_bytes(updated), raw)
            self.assertEqual(updated['provenance']['runtime_sha256'], 'b'*64)
            with self.assertRaises(assets.AssetError):
                vendor.approved_bytes(dict(updated, files={'a': 'edited'}))

    def test_checked_out_package_uses_its_own_revision(self):
        import json
        from p13_evidence import write_evidence
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pins = json.loads(Path('integration/feedback/repos.json').read_text(encoding='utf-8'))['repositories']
            resolved = root / 'resolved-repos.json'
            resolved.write_text(json.dumps({'repositories': {name: {'commit': 'f'*40 if name == 'ctm-assessment' else spec['commit']}
                                                             for name, spec in pins.items()}}), encoding='utf-8')
            write_evidence(root, {'index.html': 'a'*64}, 'b'*64, resolved)
            record = json.loads((root / 'exam-evidence.json').read_bytes())
            self.assertRegex(record['assessment'], '^[a-f0-9]{40}$')
            self.assertNotIn('ctm-assessment', record['components'])
            self.assertIn('ctm-stack', record['components'])
            self.assertEqual(record['review_refs'], {})
