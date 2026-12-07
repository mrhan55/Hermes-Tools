#!/usr/bin/env python3
"""Test suite hermes-tools (stdlib only).

Jalankan:  python3 tests/test_hermes_tools.py
Skip otomatis bila PyYAML tidak tersedia (uji parser tetap jalan).
"""
import importlib.util
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPT = os.path.join(ROOT, "hermes-tools.py")


def load_module(cfg, envf, sfile, logf):
    spec = importlib.util.spec_from_file_location("hermes_tools_under_test", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.CFG = cfg
    mod.ENVF = envf
    mod.SFILE = sfile
    mod.LOGF = logf
    return mod


SAMPLE_CFG = """\
# Komentar atas yang harus selamat
_config_version: 53

database:
  journal_mode: "wal"

model:
  default: my-model
  aliases:
    fav: openrouter/anthropic/claude-sonnet

custom_providers:
  - name: Alpha
    base_url: https://alpha.example.com/v1
    key_env: HERMES_CUSTOM_ALPHA_API_KEY
    model: m1
    api_mode: chat_completions
    models:
      m1: {}
      m2: {}
    models_discovered: true
  - name: Beta
    base_url: http://10.0.0.5:8080/v1
    key_env: HERMES_CUSTOM_BETA_API_KEY
    model: b-one
    api_mode: codex_responses

skills:
  preload: []

command_allowlist: []
"""


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ht-test-")
        self.cfg = os.path.join(self.tmp, "config.yaml")
        self.envf = os.path.join(self.tmp, ".env")
        self.sfile = os.path.join(self.tmp, "settings.json")
        self.logf = os.path.join(self.tmp, "log.txt")
        with open(self.cfg, "w") as f:
            f.write(SAMPLE_CFG)
        with open(self.envf, "w") as f:
            f.write("HERMES_CUSTOM_ALPHA_API_KEY=sk-alpha-123456\n")
        self.ht = load_module(self.cfg, self.envf, self.sfile, self.logf)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


class TestParser(Base):
    def test_reads_providers(self):
        st = self.ht.load_cfg()
        self.assertEqual(len(st["providers"]), 2)
        self.assertEqual(st["providers"][0]["name"], "Alpha")
        self.assertEqual(self.ht.pmodels(st["providers"][0]), {"m1": {}, "m2": {}})

    def test_empty_flow_mapping_is_dict_not_string(self):
        st = self.ht.load_cfg()
        models = self.ht.pmodels(st["providers"][0])
        self.assertIsInstance(models["m1"], dict)
        self.assertEqual(models["m1"], {})

    def test_scalar_types(self):
        self.assertEqual(self.ht._parse_scalar("{}"), {})
        self.assertEqual(self.ht._parse_scalar("[]"), [])
        self.assertIs(self.ht._parse_scalar("true"), True)
        self.assertIs(self.ht._parse_scalar("null"), None)
        self.assertEqual(self.ht._parse_scalar("42"), 42)
        self.assertEqual(self.ht._parse_scalar("'a: b'"), "a: b")

    def test_block_range_detected(self):
        st = self.ht.load_cfg()
        self.assertIsNotNone(st["block"])
        start, end = st["block"]
        self.assertTrue(st["lines"][start].startswith("custom_providers:"))

    def test_comments_preserved(self):
        st = self.ht.load_cfg()
        self.ht.save_cfg(st)
        with open(self.cfg) as f:
            text = f.read()
        self.assertIn("# Komentar atas yang harus selamat", text)
        self.assertIn("journal_mode", text)
        self.assertIn("command_allowlist", text)


class TestRoundTrip(Base):
    def test_roundtrip_via_internal_parser(self):
        st = self.ht.load_cfg()
        original = [dict(p) for p in st["providers"]]
        self.ht.save_cfg(st)
        again = self.ht.load_cfg()["providers"]
        self.assertEqual(again, original)

    def test_idempotent(self):
        st = self.ht.load_cfg()
        self.ht.save_cfg(st)
        with open(self.cfg) as f:
            first = f.read()
        st2 = self.ht.load_cfg()
        self.ht.save_cfg(st2)
        with open(self.cfg) as f:
            second = f.read()
        self.assertEqual(first, second)

    def test_other_sections_untouched(self):
        st = self.ht.load_cfg()
        self.ht.save_cfg(st)
        with open(self.cfg) as f:
            data = self.ht.yaml_load(f.read())
        self.assertEqual(data["database"], {"journal_mode": "wal"})
        self.assertEqual(data["model"]["default"], "my-model")
        self.assertEqual(data["model"]["aliases"],
                         {"fav": "openrouter/anthropic/claude-sonnet"})
        self.assertEqual(data["command_allowlist"], [])
        self.assertEqual(data["_config_version"], 53)

    def test_pyyaml_agrees(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("PyYAML tidak terpasang")
        st = self.ht.load_cfg()
        self.ht.save_cfg(st)
        with open(self.cfg) as f:
            got = yaml.safe_load(f.read())
        self.assertEqual(got["custom_providers"], st["providers"])
        self.assertEqual(got["model"]["default"], "my-model")


class TestEnv(Base):
    def test_set_env_creates_and_upserts(self):
        self.ht.set_env("HERMES_CUSTOM_ALPHA_API_KEY", "sk-new-999")
        self.ht.set_env("HERMES_CUSTOM_GAMMA_API_KEY", "sk-gamma")
        env = self.ht.read_env()
        self.assertEqual(env["HERMES_CUSTOM_ALPHA_API_KEY"], "sk-new-999")
        self.assertEqual(env["HERMES_CUSTOM_GAMMA_API_KEY"], "sk-gamma")
        self.assertEqual(oct(os.stat(self.envf).st_mode)[-3:], "600")

    def test_set_env_preserves_other_lines(self):
        with open(self.envf, "a") as f:
            f.write("TELEGRAM_BOT_TOKEN=abc\n")
        self.ht.set_env("HERMES_CUSTOM_ALPHA_API_KEY", "sk-x")
        with open(self.envf) as f:
            raw = f.read()
        self.assertIn("TELEGRAM_BOT_TOKEN=abc", raw)

    def test_key_env_unique_per_provider(self):
        a = self.ht.key_env_name("https://same.host/v1", "Provider A")
        b = self.ht.key_env_name("https://same.host/v1", "Provider B")
        self.assertNotEqual(a, b, "host sama harus menghasilkan key_env berbeda")
        self.assertTrue(a.startswith("HERMES_CUSTOM_SAME_HOST_"))

    def test_resolve_key_from_env(self):
        st = self.ht.load_cfg()
        p = st["providers"][0]
        self.assertEqual(self.ht.resolve_key(p), "sk-alpha-123456")


class TestModes(Base):
    def test_set_get_del_mode(self):
        self.ht.set_pmode("Alpha", "custom", ["m1"])
        self.assertEqual(self.ht.get_pmode("Alpha"), {"mode": "custom", "selected": ["m1"]})
        self.ht.del_pmode("Alpha")
        self.assertEqual(self.ht.get_pmode("Alpha")["mode"], "auto")

    def test_timeout_setting(self):
        self.assertEqual(self.ht.get_timeout(), 45)
        s = self.ht.load_settings()
        s["timeout"] = 90
        self.ht.save_settings(s)
        self.assertEqual(self.ht.get_timeout(), 90)


class TestHelpers(Base):
    def test_parse_range(self):
        ids = ["a", "b", "c", "d", "e"]
        self.assertEqual(self.ht.parse_range("1,3", ids), ["a", "c"])
        self.assertEqual(self.ht.parse_range("2-4", ids), ["b", "c", "d"])
        self.assertEqual(self.ht.parse_range("all", ids), ids)
        self.assertEqual(self.ht.parse_range("99", ids), [])
        self.assertEqual(self.ht.parse_range("x", ids), [])

    def test_find_provider(self):
        st = self.ht.load_cfg()
        self.assertEqual(self.ht.pname(self.ht.find_p(st["providers"], "Beta")), "Beta")
        self.assertIsNone(self.ht.find_p(st["providers"], "Nope"))

    def test_mask(self):
        self.assertEqual(self.ht.mask(""), "-")
        self.assertNotIn("123456789", self.ht.mask("sk-123456789"))
        self.assertIn("***", self.ht.mask("sk-123456789abc"))


class TestScreenControl(unittest.TestCase):
    """clear_screen harus aman di non-tty dan bisa dinonaktifkan lewat env."""

    def _load(self):
        spec = importlib.util.spec_from_file_location("ht_screen", SCRIPT)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def test_no_output_when_not_tty(self):
        import io
        mod = self._load()
        buf = io.StringIO()
        old = sys.stdout
        sys.stdout = buf
        try:
            mod.clear_screen()
        finally:
            sys.stdout = old
        self.assertEqual(buf.getvalue(), "", "non-tty tidak boleh menulis escape")

    def test_disabled_by_env(self):
        import io
        mod = self._load()
        os.environ["HERMES_TOOLS_NO_CLEAR"] = "1"
        buf = io.StringIO()
        old = sys.stdout
        sys.stdout = buf
        try:
            mod.clear_screen()
        finally:
            sys.stdout = old
            del os.environ["HERMES_TOOLS_NO_CLEAR"]
        self.assertEqual(buf.getvalue(), "")

    def test_pause_survives_eof(self):
        import builtins
        mod = self._load()
        orig = builtins.input
        builtins.input = lambda *a, **k: (_ for _ in ()).throw(EOFError())
        try:
            mod.pause()  # tidak boleh melempar
        finally:
            builtins.input = orig

    def test_restart_self_uses_execv(self):
        """restart_self harus memanggil os.execv dengan interpreter + path tool."""
        mod = self._load()
        calls = []
        orig = mod.os.execv
        mod.os.execv = lambda exe, argv: calls.append((exe, argv))
        try:
            mod.restart_self("/usr/local/bin/hermes-tools")
        finally:
            mod.os.execv = orig
        self.assertEqual(len(calls), 1)
        exe, argv = calls[0]
        self.assertEqual(exe, sys.executable)
        self.assertEqual(argv[0], sys.executable)
        self.assertEqual(argv[1], "/usr/local/bin/hermes-tools")

    def test_restart_self_handles_failure(self):
        """Bila execv gagal, beri pesan dan kembalikan False (tidak crash)."""
        mod = self._load()
        orig = mod.os.execv
        mod.os.execv = lambda *a: (_ for _ in ()).throw(OSError("boom"))
        try:
            self.assertFalse(mod.restart_self("/tmp/x"))
        finally:
            mod.os.execv = orig


class TestRulesDetection(unittest.TestCase):
    """Deteksi file aturan harus mengikuti konvensi Hermes (termasuk agents.md huruf kecil)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ht-rules-")
        # /tmp bisa berupa symlink di macOS (/var -> /private/var), jadi
        # seluruh pembandingan path memakai bentuk yang sudah di-resolve.
        self.tmp_real = os.path.realpath(self.tmp)
        self.home = os.path.join(self.tmp_real, "home")
        os.makedirs(self.home, exist_ok=True)
        self.script = os.path.join(HERE, "..", "hermes-tools.py")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _load(self, cwd):
        spec = importlib.util.spec_from_file_location("ht_rules", SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mod.HOME = os.path.realpath(self.home)
        mod.SFILE = os.path.join(mod.HOME, "settings.json")
        mod.CFG = os.path.join(mod.HOME, "config.yaml")
        old = os.getcwd()
        os.chdir(os.path.realpath(cwd))
        self.addCleanup(os.chdir, old)
        return mod

    def test_detects_lowercase_agents_md(self):
        p = os.path.join(self.tmp_real, "agents.md")
        with open(p, "w") as f:
            f.write("# agents.md\n")
        m = self._load(self.tmp_real)
        self.assertIn(p, m.find_rules())

    def test_detects_uppercase_agents_md(self):
        p = os.path.join(self.tmp_real, "AGENTS.md")
        with open(p, "w") as f:
            f.write("# AGENTS.md\n")
        m = self._load(self.tmp_real)
        self.assertIn(p, m.find_rules())

    def test_detects_override_first(self):
        for name in ("AGENTS.override.md", "AGENTS.md", "agents.md"):
            with open(os.path.join(self.tmp_real, name), "w") as f:
                f.write(f"# {name}\n")
        m = self._load(self.tmp_real)
        found = m.find_rules()
        self.assertEqual(len([p for p in found if p.startswith(self.tmp_real)]), 3)

    def test_finds_in_parent_directory(self):
        sub = os.path.join(self.tmp_real, "proj", "src")
        os.makedirs(sub)
        p = os.path.join(self.tmp_real, "agents.md")
        with open(p, "w") as f:
            f.write("# parent\n")
        m = self._load(sub)
        self.assertIn(p, m.find_rules(), "harus menemukan agents.md di direktori induk")

    def test_template_uses_lowercase_name(self):
        p = os.path.join(self.tmp_real, "agents.md")
        m = self._load(self.tmp_real)
        m.pick_new_rules = lambda: p
        import builtins
        orig = builtins.input
        builtins.input = lambda *a, **k: "y"
        try:
            m.rules_init()
        finally:
            builtins.input = orig
        self.assertTrue(os.path.exists(p))
        with open(p) as f:
            self.assertTrue(f.read().startswith("# agents.md"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
