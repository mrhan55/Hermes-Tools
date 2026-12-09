"""Safety regressions: all writes target disposable fixtures, never live config."""
import hashlib
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest

import yaml  # Required independent oracle: missing dependency must fail CI.

SCRIPT = Path(__file__).resolve().parents[1] / "hermes-tools.py"


def load_tool(home):
    spec = importlib.util.spec_from_file_location("ht_safety", SCRIPT)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    tool.HOME = str(home)
    tool.CFG = str(home / "config.yaml")
    tool.ENVF = str(home / ".env")
    tool.SFILE = str(home / "settings.json")
    tool.LOGF = str(home / "sync.log")
    return tool


class ConfigSafety(unittest.TestCase):
    def setUp(self):
        self.sandbox = tempfile.TemporaryDirectory(prefix="ht-safety-")
        self.addCleanup(self.sandbox.cleanup)
        self.home = Path(self.sandbox.name)
        self.cfg = self.home / "config.yaml"
        self.tool = load_tool(self.home)

    def seed(self, sequence_indent=""):
        text = (
            "# untouched prefix\nmodel:\n  default: keep-me\ncustom_providers:\n"
            + sequence_indent + "- name: Alpha\n"
            + sequence_indent + "  base_url: https://example.invalid/v1\n"
            + sequence_indent + "  key_env: TEST_API_KEY\n"
            + sequence_indent + "  models:\n"
            + sequence_indent + "    m1: {}\n"
            + "\nskills:\n  preload: []\n# untouched suffix\n"
        )
        self.cfg.write_text(text, encoding="utf-8")
        return text

    def test_indentless_sequence_roundtrip(self):
        original = self.seed()
        expected = yaml.safe_load(original)
        first = None
        for iteration in range(3):
            state = self.tool.load_cfg()
            self.tool.save_cfg(state)
            actual = self.cfg.read_text(encoding="utf-8")
            try:
                parsed = yaml.safe_load(actual)
            except yaml.YAMLError as exc:
                self.fail("save_cfg corrupted valid indentless YAML: " + str(exc))
            self.assertEqual(parsed, expected)
            if first is not None:
                self.assertEqual(actual, first)
            first = actual
            self.assertEqual(actual.count(self.tool.MARKER), 1)


    def test_valid_candidate_creates_backup_after_validation(self):
        original = self.seed("  ")
        backup = self.home / "config.yaml.bak"
        state = self.tool.load_cfg()
        self.tool.save_cfg(state)
        self.assertEqual(backup.read_text(encoding="utf-8"), original)
    def test_invalid_input_is_rejected_without_touching_backup(self):
        self.seed()
        self.cfg.write_text("model: [broken\n", encoding="utf-8")
        backup = self.home / "config.yaml.bak"
        backup.write_text("known-good-backup", encoding="utf-8")
        before = self.cfg.read_bytes()
        with self.assertRaises(self.tool.YamlError):
            self.tool.load_cfg()
        self.assertEqual(self.cfg.read_bytes(), before)
        self.assertEqual(backup.read_text(), "known-good-backup")


    def test_invalid_candidate_is_rejected_before_backup(self):
        self.seed("  ")
        state = self.tool.load_cfg()
        before = self.cfg.read_bytes()
        self.tool.yaml_dump = lambda *args: "  - name: [broken"
        with self.assertRaises(self.tool.YamlError):
            self.tool.save_cfg(state)
        self.assertEqual(self.cfg.read_bytes(), before)
        self.assertFalse((self.home / "config.yaml.bak").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
