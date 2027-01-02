import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml


class SecretTemplateTest(unittest.TestCase):
    def test_only_reviewed_runtime_expression_is_exempt(self):
        root = Path(__file__).resolve().parents[3]
        path = Path("ansible/roles/postgresql/tasks/main.yml")
        source = (root / path).read_text()
        task, = (t for t in yaml.safe_load(source) if "postgresql_secret" in t.get("vars", {}))
        self.assertIs(task["no_log"], True)
        self.assertIn("generated.env", task["vars"]["postgresql_password"])
        literal = source.replace("{{ postgresql_url | b64encode }}", "ZmFrZV9ub3RfYV9yZWFsX3NlY3JldA==")
        for name, data, expected in [(path, source, 0), (path, literal, 1),
                                     (Path("other.yml"), source, 1)]:
            with self.subTest(name=name, expected=expected), tempfile.TemporaryDirectory() as tmp:
                target = Path(tmp) / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(data)
                scan = subprocess.run(
                    ["gitleaks", "dir", ".", "--config", str(root / ".gitleaks.toml"),
                     "--redact", "--no-banner", "--exit-code", "42"],
                    capture_output=True, cwd=tmp, check=False)
                self.assertEqual(scan.returncode, 42 if expected else 0)
