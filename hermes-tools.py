#!/usr/bin/env python3
"""
Hermes Tools by NETMEDIA
Unofficial helper CLI untuk mengelola Custom Provider (CPS) dan file aturan
proyek (AGENTS.md / .hermes.md) pada Hermes Agent.

Setara fitur dengan OpenCode-Tools, tapi menyesuaikan skema Hermes:
  - config  : ~/.hermes/config.yaml  -> custom_providers: [ {name, base_url, ...} ]
  - secrets : ~/.hermes/.env         -> HERMES_CUSTOM_<HOST>_<HASH>_API_KEY
  - rules   : ./AGENTS.md | ./.hermes.md | ~/.hermes/*.md

Python 3 stdlib saja. YAML ditulis/dibaca lewat implementasi kecil sendiri supaya
blok komentar besar di config.yaml tidak hilang dan tidak butuh PyYAML.
"""
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

VERSION = "1.0.7"

HOME = os.path.expanduser(os.environ.get("HERMES_HOME", "~/.hermes"))


def _home(*parts):
    return os.path.join(HOME, *parts)


CFG = _home("config.yaml")
ENVF = _home(".env")
SFILE = _home(".hermes-tools.json")
LOGF = _home("hermes-tools.log")

R, G, Y, B, C, W, D, X = (
    "\033[91m", "\033[92m", "\033[93m", "\033[94m",
    "\033[96m", "\033[97m", "\033[90m", "\033[0m",
)

BACK = ("0", "back", "b", "")


def _tty():
    return sys.stdout.isatty() and not os.environ.get("NO_COLOR")


def colorize(text):
    """Strip ANSI when output is piped so logs stay clean."""
    if _tty():
        return text
    return re.sub(r"\033\[[0-9;]*m", "", text)


def out(msg=""):
    print(colorize(str(msg)))


def _strip_ansi(text):
    """Buang kode warna ANSI untuk menghitung lebar tampak sebuah string."""
    return re.sub(r"\033\[[0-9;]*m", "", str(text))


# ---------------------------------------------------------------------------
# Settings  (~/.hermes/.hermes-tools.json)
# ---------------------------------------------------------------------------

def load_settings():
    try:
        with open(SFILE) as f:
            d = json.load(f)
        if isinstance(d, dict):
            d.setdefault("timeout", 45)
            d.setdefault("modes", {})
            return d
    except Exception:
        pass
    return {"timeout": 45, "modes": {}}


def save_settings(d):
    os.makedirs(os.path.dirname(SFILE), exist_ok=True)
    with open(SFILE, "w") as f:
        json.dump(d, f, indent=2)


def get_timeout():
    try:
        return max(5, int(load_settings().get("timeout", 45)))
    except Exception:
        return 45


def set_timeout():
    cur = get_timeout()
    out(f"\n{C}--- Pengaturan Timeout Sync ---{X}")
    out(f"Timeout aktif saat ini : {Y}{cur} detik{X}")
    out("Rekomendasi            : 20 - 120 detik")
    raw = input("Masukkan timeout baru dalam detik [0/back kembali]: ").strip().lower()
    if raw in BACK:
        return
    try:
        val = int(raw)
        if val < 5:
            raise ValueError
        st = load_settings()
        st["timeout"] = val
        save_settings(st)
        out(f"{G}[OK] Timeout sync diubah menjadi {val} detik.{X}")
    except ValueError:
        out(f"{R}[!] Masukkan angka bulat minimal 5 detik.{X}")


# ---------------------------------------------------------------------------
# Minimal YAML: hanya butuh block-mapping + block-sequence + scalar.
# Struktur config.yaml Hermes memakai subset ini, jadi cukup aman.
# ---------------------------------------------------------------------------

class YamlError(Exception):
    pass


def _split_comment(line):
    """Pisahkan komentar '#' yang berada di luar tanda kutip."""
    q = None
    for i, ch in enumerate(line):
        if q:
            if ch == q:
                q = None
        elif ch in "\"'":
            q = ch
        elif ch == "#" and (i == 0 or line[i - 1] in " \t"):
            return line[:i]
    return line


def _parse_scalar(tok):
    tok = tok.strip()
    if tok == "":
        return None
    if tok in ("{}", "{ }"):
        return {}
    if tok in ("[]", "[ ]"):
        return []
    if tok.startswith("{") and not tok.endswith("}"):
        raise YamlError("flow mapping tidak ditutup")
    if tok.startswith("[") and not tok.endswith("]"):
        raise YamlError("flow sequence tidak ditutup")
    if len(tok) >= 1 and tok[0] in "\"'" and (len(tok) < 2 or tok[-1] != tok[0]):
        raise YamlError("string tidak ditutup")
    if tok.startswith("{") and tok.endswith("}"):
        # flow-mapping sederhana: {a: b, c: 1}
        body = tok[1:-1].strip()
        if not body:
            return {}
        res = {}
        for part in re.split(r",(?![^'\"]*['\"])", body):
            if ":" in part:
                k, v = part.split(":", 1)
                res[_parse_scalar(k)] = _parse_scalar(v)
        return res
    if tok.startswith("[") and tok.endswith("]"):
        body = tok[1:-1].strip()
        if not body:
            return []
        return [_parse_scalar(p) for p in body.split(",")]
    if len(tok) >= 2 and tok[0] == tok[-1] and tok[0] in "\"'":
        body = tok[1:-1]
        if tok[0] == '"':
            body = body.replace('\\"', '"').replace("\\n", "\n").replace("\\\\", "\\")
        else:
            body = body.replace("''", "'")
        return body
    if tok in ("null", "~", "Null", "NULL"):
        return None
    if tok in ("true", "True", "TRUE", "yes", "Yes"):
        return True
    if tok in ("false", "False", "FALSE", "no", "No"):
        return False
    try:
        return int(tok)
    except ValueError:
        pass
    try:
        return float(tok)
    except ValueError:
        pass
    return tok


def _strip_blank(lines):
    """Buang baris kosong & komentar penuh, kembalikan (indent, text)."""
    res = []
    for ln in lines:
        s = _split_comment(ln).rstrip()
        if not s.strip():
            continue
        res.append((len(s) - len(s.lstrip(" ")), s.strip()))
    return res


def _parse_block(tokens, pos, indent):
    if pos >= len(tokens):
        return None, pos
    cur_indent, text = tokens[pos]
    if cur_indent < indent:
        return None, pos
    if text.startswith("- "):
        return _parse_seq(tokens, pos, cur_indent)
    return _parse_map(tokens, pos, cur_indent)


def _parse_seq(tokens, pos, indent):
    seq = []
    while pos < len(tokens):
        ind, text = tokens[pos]
        if ind != indent or not text.startswith("- "):
            break
        rest = text[2:].strip()
        pos += 1
        if rest == "":
            val, pos = _parse_block(tokens, pos, indent + 1)
            seq.append(val)
        elif ":" in rest and not rest.startswith(("'", '"')):
            # inline map pada item sequence: "- name: X"
            sub_indent = indent + 2
            sub = [(sub_indent, rest)]
            while pos < len(tokens) and tokens[pos][0] > indent:
                sub.append(tokens[pos])
                pos += 1
            val, _ = _parse_map(sub, 0, sub_indent)
            seq.append(val)
        else:
            seq.append(_parse_scalar(rest))
    return seq, pos


def _parse_map(tokens, pos, indent):
    mp = {}
    while pos < len(tokens):
        ind, text = tokens[pos]
        if ind < indent:
            break
        if ind > indent:
            break
        if text.startswith("- "):
            break
        m = re.match(r"^([^:]+):\s*(.*)$", text)
        if not m:
            raise YamlError(f"baris YAML tidak dikenali pada indent {ind}")
        key = _parse_scalar(m.group(1))
        rest = m.group(2).strip()
        pos += 1
        if rest == "":
            if pos < len(tokens) and (tokens[pos][0] > indent or
                                      (tokens[pos][0] == indent and tokens[pos][1].startswith("- "))):
                val, pos = _parse_block(tokens, pos, tokens[pos][0])
            else:
                val = None
        elif rest in ("|", ">", "|-", ">-", "|+", ">+"):
            # block scalar: makan semua baris yang lebih dalam
            chunks = []
            while pos < len(tokens) and tokens[pos][0] > indent:
                chunks.append(tokens[pos][1])
                pos += 1
            val = ("\n" if rest[0] == "|" else " ").join(chunks)
        else:
            val = _parse_scalar(rest)
        mp[key] = val
    return mp, pos


def yaml_load(text):
    tokens = _strip_blank(text.splitlines())
    if not tokens:
        return {}
    data, pos = _parse_block(tokens, 0, tokens[0][0])
    if pos != len(tokens):
        raise YamlError("baris YAML tidak terpakai setelah parsing")
    return data if data is not None else {}


def yaml_dump(obj, indent=0):
    """Emit YAML block-style untuk dict/list/scalar."""
    pad = "  " * indent
    lines = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            key = str(k)
            if isinstance(v, dict):
                if v:
                    lines.append(f"{pad}{key}:")
                    lines.append(yaml_dump(v, indent + 1))
                else:
                    lines.append(f"{pad}{key}: {{}}")
            elif isinstance(v, list):
                if v:
                    lines.append(f"{pad}{key}:")
                    lines.append(yaml_dump(v, indent + 1))
                else:
                    lines.append(f"{pad}{key}: []")
            else:
                lines.append(f"{pad}{key}: {_scalar(v)}")
    elif isinstance(obj, list):
        for item in obj:
            if isinstance(item, dict) and item:
                sub = yaml_dump(item, indent + 1).splitlines()
                sub[0] = sub[0].replace("  " * (indent + 1), "", 1)
                lines.append(f"{pad}- {sub[0]}")
                lines.extend(sub[1:])
            elif isinstance(item, list):
                lines.append(f"{pad}-")
                lines.append(yaml_dump(item, indent + 1))
            else:
                lines.append(f"{pad}- {_scalar(item)}")
    return "\n".join(lines)


def _scalar(v):
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    s = str(v)
    if s == "" or re.search(r"[:#\[\]{},&*!|>'\"%@`]", s) or s.strip() != s:
        return "'" + s.replace("'", "''") + "'"
    return s


# ---------------------------------------------------------------------------
# Config: baca blok custom_providers tanpa menyentuh komentar file
# ---------------------------------------------------------------------------

def _validated_yaml(text):
    """Validate YAML with the stdlib parser used by this tool."""
    try:
        data = yaml_load(text)
    except YamlError:
        raise
    if not isinstance(data, dict):
        raise YamlError("Config harus berupa mapping; tidak ada penulisan.")
    return data


def load_cfg():
    """Baca custom_providers dari config.yaml.

    Mengembalikan dict {providers: list, raw_text: str, block: (start,end)}
    """
    if not os.path.exists(CFG):
        return {"providers": [], "lines": [], "block": None}
    with open(CFG, encoding="utf-8") as f:
        raw = f.read()
    data = _validated_yaml(raw)
    provs = data.get("custom_providers")
    if not isinstance(provs, list):
        provs = []
    lines = raw.splitlines()
    block = _find_block(lines, "custom_providers")
    return {"providers": provs, "lines": lines, "block": block, "data": data}


MARKER = "# `custom_providers` dikelola oleh hermes-tools (blok ini ditulis ulang)."


def _find_block(lines, key):
    """Cari rentang baris blok top-level `key:` -> (start, end).

    Baris komentar tepat DI ATAS key yang dibuat tool ini (MARKER) ikut
    dihitung sebagai bagian blok, supaya penulisan berulang tidak
    menduplikasi header.
    """
    start = None
    for i, ln in enumerate(lines):
        if re.match(rf"^{re.escape(key)}\s*:", ln):
            start = i
            break
    if start is None:
        return None
    begin = start
    while begin > 0 and lines[begin - 1].strip() == MARKER.strip():
        begin -= 1
    end = len(lines)
    for j in range(start + 1, len(lines)):
        ln = lines[j]
        if not ln.strip() or ln.lstrip().startswith("#"):
            continue
        if not ln.startswith((" ", "\t")) and not re.match(r"^-(?:\s|$)", ln):
            end = j
            break
    return (begin, end)


def save_cfg(state):
    """Tulis ulang hanya blok custom_providers, sisanya utuh."""
    provs = state["providers"]
    body = yaml_dump(provs, 1) if provs else "  []"
    header = MARKER + "\n"
    new_block = header + "custom_providers:\n" + body + "\n"

    lines = state["lines"]
    block = state.get("block")
    os.makedirs(os.path.dirname(CFG), exist_ok=True)

    if block:
        start, end = block
        new_lines = lines[:start] + new_block.rstrip("\n").splitlines() + lines[end:]
    else:
        new_lines = lines + ["", "custom_providers:"] + body.splitlines()

    text = "\n".join(new_lines).rstrip("\n") + "\n"
    _validated_yaml(text)
    if os.path.exists(CFG):
        shutil.copy2(CFG, CFG + ".bak")
    tmp = CFG + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, CFG)
    state["lines"] = text.splitlines()
    state["block"] = _find_block(state["lines"], "custom_providers")


# ---------------------------------------------------------------------------
# .env helpers
# ---------------------------------------------------------------------------

def read_env():
    d = {}
    if not os.path.exists(ENVF):
        return d
    with open(ENVF, encoding="utf-8", errors="replace") as f:
        for ln in f:
            ln = ln.rstrip("\n")
            m = re.match(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$", ln)
            if m:
                val = m.group(2).strip()
                if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
                    val = val[1:-1]
                d[m.group(1)] = val
    return d


def set_env(key, value):
    """Upsert satu variabel di .env, pertahankan baris lain."""
    os.makedirs(os.path.dirname(ENVF), exist_ok=True)
    lines = []
    if os.path.exists(ENVF):
        with open(ENVF, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
    pat = re.compile(rf"^\s*{re.escape(key)}\s*=")
    replaced = False
    for i, ln in enumerate(lines):
        if pat.match(ln):
            lines[i] = f"{key}={value}"
            replaced = True
            break
    if not replaced:
        lines.append(f"{key}={value}")
    tmp = ENVF + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    os.chmod(tmp, 0o600)
    os.replace(tmp, ENVF)


def key_env_name(base_url, provider_name=None, explicit=None):
    """Buat nama variabel .env unik per provider.

    Hash ikut memasukkan nama provider supaya dua provider dengan host sama
    (mis. dua key berbeda untuk satu endpoint) tidak saling menimpa di .env.
    """
    if explicit:
        return explicit
    host = re.sub(r"^https?://", "", base_url or "").split("/")[0]
    host = re.sub(r"[^A-Za-z0-9]", "_", host).upper()
    import hashlib
    salt = f"{base_url or host}::{provider_name or ''}"
    h = hashlib.sha256(salt.encode()).hexdigest()[:8].upper()
    return f"HERMES_CUSTOM_{host}_{h}_API_KEY"


# ---------------------------------------------------------------------------
# Provider mode bookkeeping
# ---------------------------------------------------------------------------

def get_pmode(pid):
    return load_settings()["modes"].get(pid, {"mode": "auto", "selected": []})


def set_pmode(pid, mode, selected=None):
    st = load_settings()
    st["modes"][pid] = {"mode": mode, "selected": list(selected or [])}
    save_settings(st)


def del_pmode(pid):
    st = load_settings()
    if pid in st["modes"]:
        del st["modes"][pid]
        save_settings(st)


def pname(p):
    return p.get("name", "?")


def pmodels(p):
    ms = p.get("models")
    return ms if isinstance(ms, dict) else {}


def find_p(provs, pid):
    for p in provs:
        if pname(p) == pid:
            return p
    return None


# ---------------------------------------------------------------------------
# Model fetching
# ---------------------------------------------------------------------------

def fetch_models(url, key):
    headers = {"User-Agent": f"hermes-tools/{VERSION}"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    base = url.rstrip("/")
    if base.endswith("/v1"):
        target = base + "/models"
    else:
        target = base + "/models"
    req = urllib.request.Request(target, headers=headers)
    with urllib.request.urlopen(req, timeout=get_timeout()) as r:
        data = json.loads(r.read().decode())
    ids = []
    if isinstance(data, dict):
        rows = data.get("data") or data.get("models") or []
    elif isinstance(data, list):
        rows = data
    else:
        rows = []
    for m in rows:
        if isinstance(m, dict):
            mid = m.get("id") or m.get("name")
            if mid:
                ids.append(str(mid))
        elif isinstance(m, str):
            ids.append(m)
    return {mid: {} for mid in dict.fromkeys(ids)}


def fetch_with_log(pid, url, key):
    try:
        models = fetch_models(url, key)
        if not models:
            out(f"{Y}[!] {pid}: endpoint merespons OK tapi daftar model kosong.{X}")
            return None
        return models
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="ignore")[:120].strip()
        msg = f"HTTP {e.code} ({e.reason}) - cek API key/URL | {body}"
    except urllib.error.URLError as e:
        msg = f"Jaringan/Timeout ({e.reason}) - cek IP, port, atau server"
    except TimeoutError:
        msg = f"Timeout > {get_timeout()} detik - server terlalu lama merespons"
    except json.JSONDecodeError:
        msg = "Respons bukan JSON valid - pastikan Base URL berakhiran /v1"
    except Exception as e:
        msg = f"{type(e).__name__}: {e}"
    out(f"{R}[ERR] {pid}: gagal sync -> {msg}{X}")
    try:
        os.makedirs(os.path.dirname(LOGF), exist_ok=True)
        with open(LOGF, "a") as lf:
            lf.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {pid} ({url}): {msg}\n")
    except Exception:
        pass
    return None


def mask(k):
    if not k:
        return "-"
    if len(k) <= 8:
        return k[:2] + "***"
    return k[:4] + "***" + k[-4:]


# ---------------------------------------------------------------------------
# UI helpers
# ---------------------------------------------------------------------------

def list_p(provs, show_detail=False):
    """Daftar provider ringkas: satu baris per provider.

    Format sengaja dibuat pendek (mirip OpenCode-Tools) supaya tidak melipat
    di terminal sempit: nama, mode, URL, key yang sudah dimaskir, jumlah model.
    Detail model & default ditampilkan terpisah lewat `show_detail` atau menu [7].
    """
    if not provs:
        out("\nBelum ada custom provider.")
        return []
    out("\nDaftar Custom Provider:")
    names = []
    for i, p in enumerate(provs, 1):
        pid = pname(p)
        names.append(pid)
        md = "Custom" if get_pmode(pid).get("mode") == "custom" else "Auto"
        key_val = resolve_key(p)
        key_txt = mask(key_val) if key_val else "-"
        active = "*" if p.get("model") else " "
        n = len(pmodels(p))
        out(f" {active}{i}. {pid} [{md}] | {p.get('base_url', '-')} | "
            f"Key: {key_txt} | {n} model")
        if show_detail:
            dflt = p.get("model") or "-"
            out(f"      default: {dflt}")
            ms = list(pmodels(p).keys())
            if ms:
                # Tampilkan model dalam beberapa kolom agar tidak memanjang ke bawah
                preview = ms[:6]
                more = "" if len(ms) <= 6 else f" (+{len(ms) - 6} lainnya)"
                out(f"      model  : {', '.join(preview)}{more}")
    return names


def pick_p(provs, prompt="Pilih nomor [0/back kembali]: "):
    names = list_p(provs)
    if not names:
        return None
    out(" 0. Kembali (atau ketik 'back')")
    raw = input(prompt).strip().lower()
    if raw in BACK:
        return None
    try:
        idx = int(raw) - 1
        if 0 <= idx < len(names):
            return names[idx]
    except ValueError:
        pass
    out(f"{R}[!] Pilihan tidak valid.{X}")
    return None


def parse_range(raw, ids, allow_all=True):
    if not raw:
        return []
    if allow_all and raw == "all":
        return list(ids)
    chosen = []
    try:
        for part in raw.split(","):
            part = part.strip()
            if not part:
                continue
            if "-" in part:
                a, b = [int(x) for x in part.split("-", 1)]
                for k in range(a, b + 1):
                    if 1 <= k <= len(ids) and ids[k - 1] not in chosen:
                        chosen.append(ids[k - 1])
            else:
                k = int(part)
                if 1 <= k <= len(ids) and ids[k - 1] not in chosen:
                    chosen.append(ids[k - 1])
    except ValueError:
        out(f"{R}[!] Format pilihan tidak valid.{X}")
        return []
    return chosen


def select_models_ui(all_models, prev_sel=None):
    ids = list(all_models.keys())
    prev = set(prev_sel or [])
    out(f"\n{C}--- Pilih Model ({len(ids)} tersedia) ---{X}")
    for i, mid in enumerate(ids, 1):
        mark = "*" if mid in prev else " "
        out(f"  [{i:>3}] {mark} {mid}")
    out("Ketik nomor dipisah koma/rentang (contoh: 1,3,5-7), 'all', atau '0/back' batal:")
    raw = input("Pilihan model: ").strip().lower()
    if raw in BACK:
        return None
    chosen = parse_range(raw, ids)
    if not chosen:
        out(f"{R}[!] Tidak ada model yang dipilih.{X}")
        return None
    return chosen


def resolve_key(p):
    """Ambil API key dari key_env (file .env) atau api_key inline."""
    if p.get("api_key"):
        return str(p["api_key"])
    ke = p.get("key_env")
    if ke:
        return read_env().get(ke, "")
    return ""


# ---------------------------------------------------------------------------
# CPS actions
# ---------------------------------------------------------------------------

def sync_pid(state, pid, force_prompt=True):
    provs = state["providers"]
    p = find_p(provs, pid)
    if not p:
        return False
    url = p.get("base_url", "")
    if not url:
        out(f"{Y}[!] {pid}: base_url kosong, dilewati.{X}")
        return False
    key = resolve_key(p)
    if not key:
        out(f"{Y}[!] {pid}: API key untuk {p.get('key_env', '-')} tidak ditemukan di .env.{X}")

    pm = get_pmode(pid)
    mode = pm.get("mode", "auto")
    action = "all"
    if force_prompt and mode == "custom":
        prev = pm.get("selected", [])
        out(f"\n{Y}[*] Provider '{pid}' memakai Custom Model Selection ({len(prev)} model terpilih).{X}")
        out("  [1] Use last customed model (sinkronkan hanya model pilihan terakhir)")
        out("  [2] Sync all (masukkan semua model & ubah ke Auto Sync)")
        out("  [3] Pilih ulang custom model")
        out("  [0] Lewati provider ini")
        ch = input("Pilih [0-3]: ").strip().lower()
        if ch in BACK:
            return False
        if ch == "1":
            action = "last"
        elif ch == "2":
            action = "all_auto"
        elif ch == "3":
            action = "pick"
        else:
            out(f"{R}[!] Pilihan tidak valid, dilewati.{X}")
            return False

    models = fetch_with_log(pid, url, key)
    if not models:
        return False

    if action == "last":
        prev = [m for m in pm.get("selected", [])]
        kept = {m: {} for m in prev if m in models}
        if not kept:
            out(f"{Y}[!] Tidak ada model pilihan terakhir yang tersisa di server. Pilih ulang:{X}")
            chosen = select_models_ui(models, prev)
            if not chosen:
                return False
            p["models"] = {m: {} for m in chosen}
            set_pmode(pid, "custom", chosen)
        else:
            p["models"] = kept
            set_pmode(pid, "custom", list(kept.keys()))
        if p.get("model") not in pmodels(p):
            p["model"] = next(iter(pmodels(p)), p.get("model"))
        p["models_discovered"] = True
        out(f"{G}[OK] {pid}: {len(pmodels(p))}/{len(models)} custom model disinkronkan.{X}")
        return True

    if action == "pick":
        chosen = select_models_ui(models, pm.get("selected", []))
        if not chosen:
            return False
        p["models"] = {m: {} for m in chosen}
        set_pmode(pid, "custom", chosen)
        if p.get("model") not in pmodels(p):
            p["model"] = chosen[0]
        p["models_discovered"] = True
        out(f"{G}[OK] {pid}: {len(chosen)}/{len(models)} custom model disimpan.{X}")
        return True

    p["models"] = models
    if action == "all_auto":
        set_pmode(pid, "auto", [])
    if p.get("model") not in pmodels(p):
        p["model"] = next(iter(models), p.get("model"))
    p["models_discovered"] = True
    out(f"{G}[OK] {pid}: {len(models)} model disinkronkan (default: {p.get('model')}).{X}")
    return True


def detail_p(provs):
    """Menu [7]: detail per provider (format lama: blok 6 baris per provider).

    Key tetap dipanggil dari .env lewat resolve_key() dan dimaskir.
    """
    if not provs:
        out("\nBelum ada custom provider.")
        input("\nTekan Enter untuk kembali ke menu utama...")
        return
    for idx, p in enumerate(provs, 1):
        pid = pname(p)
        md = "Custom" if get_pmode(pid).get("mode") == "custom" else "Auto"
        ke = p.get("key_env", "-")
        keyval = resolve_key(p)
        out(f"\n{C}[{idx}] {pid} [{md}]{X}")
        out(f"    base_url   : {p.get('base_url', '-')}")
        out(f"    api_mode   : {p.get('api_mode', '-')}")
        out(f"    key_env    : {ke}  ({mask(keyval) if keyval else 'TIDAK ADA DI .env'})")
        out(f"    model      : {p.get('model', '-')}")
        ms = list(pmodels(p).keys())
        if not ms:
            out("    (Belum ada model, silakan Sync dulu)")
        else:
            for i, m in enumerate(ms, 1):
                star = "*" if m == p.get("model") else " "
                out(f"    {i:>3}. {star} {m}")
    input("\nTekan Enter untuk kembali ke menu utama...")


def add_p(state):
    provs = state["providers"]
    pid = name = url = key = ""
    api_mode = "chat_completions"
    mode_choice = "1"
    step = 0
    while step < 6:
        if step == 0:
            v = input("Nama provider (contoh: 9ROUTER NETMEDIA | 0/back menu): ").strip()
            if not v or v.lower() in BACK:
                return
            if find_p(provs, v):
                out(f"{R}Provider dengan nama itu sudah ada.{X}")
                continue
            pid = v
            step = 1
        elif step == 1:
            v = input(f"Base URL (contoh https://host/v1) ('back' ulang nama): ").strip().rstrip("/")
            if v.lower() in BACK:
                step = 0
                continue
            if not v:
                continue
            url = v
            step = 2
        elif step == 2:
            v = input("API Key (kosongkan jika endpoint tanpa auth) ('back' ulang URL): ").strip()
            if v.lower() in BACK and v:
                step = 1
                continue
            key = v
            step = 3
        elif step == 3:
            out("\nMode API:")
            out("  [1] chat_completions  (OpenAI-compatible standar)")
            out("  [2] codex_responses   (endpoint /responses gaya Codex)")
            out("  [0] Kembali ubah API Key ('back')")
            v = input("Pilih mode [1-2 / back]: ").strip().lower()
            if v in BACK:
                step = 2
                continue
            if v == "1":
                api_mode = "chat_completions"
                step = 4
            elif v == "2":
                api_mode = "codex_responses"
                step = 4
            else:
                out(f"{R}[!] Pilihan tidak valid.{X}")
        elif step == 4:
            out("\nMode sinkronisasi model:")
            out("  [1] Auto Sync (semua model masuk otomatis)")
            out("  [2] Custom Selection Model (pilih model tertentu saja)")
            out("  [0] Kembali ubah mode API ('back')")
            v = input("Pilih mode [1-2 / back]: ").strip().lower()
            if v in BACK:
                step = 3
                continue
            if v in ("1", "2"):
                mode_choice = v
                step = 5
            else:
                out(f"{R}[!] Pilihan tidak valid.{X}")
        elif step == 5:
            ke = key_env_name(url, pid)
            holder = next((x for x in provs if x.get("key_env") == ke), None)
            if holder:
                suffix = re.sub(r"[^A-Za-z0-9]", "", pid).upper()[:12]
                ke = ke.replace("_API_KEY", f"_{suffix}_API_KEY")
            default_name = re.sub(r"[^A-Za-z0-9]+", "-", pid).strip("-").lower() or "model"
            v = input(f"Nama model default (boleh kosong, nanti diisi saat sync) [{default_name}]: ").strip()
            entry = {
                "name": pid,
                "base_url": url,
                "key_env": ke,
                "model": v or default_name,
                "api_mode": api_mode,
                "models": {},
            }
            if key:
                set_env(ke, key)
                out(f"{G}[OK] API key disimpan ke {ENVF} sebagai {ke}{X}")
            else:
                out(f"{Y}[!] Tanpa API key. Set manual: {ke}=... di {ENVF}{X}")
            provs.append(entry)
            if mode_choice == "1":
                set_pmode(pid, "auto", [])
                sync_pid(state, pid, force_prompt=False)
            else:
                models = fetch_with_log(pid, url, key)
                if models:
                    chosen = select_models_ui(models)
                    if chosen:
                        entry["models"] = {m: {} for m in chosen}
                        entry["model"] = chosen[0]
                        entry["models_discovered"] = True
                        set_pmode(pid, "custom", chosen)
                        out(f"{G}[OK] {pid}: {len(chosen)}/{len(models)} custom model disimpan.{X}")
                    else:
                        set_pmode(pid, "custom", [])
                        out(f"{Y}[!] Provider disimpan tanpa model. Jalankan Sync nanti.{X}")
                else:
                    set_pmode(pid, "custom", [])
            save_cfg(state)
            return


def update_p(state):
    provs = state["providers"]
    while True:
        pid = pick_p(provs)
        if not pid:
            return
        p = find_p(provs, pid)
        nu = nk = ""
        step = 0
        while step < 2:
            if step == 0:
                v = input(f"Base URL baru [{p.get('base_url', '')}] (Enter skip / 'back' pilih ulang): ").strip().rstrip("/")
                if v.lower() in BACK:
                    step = -1
                    break
                nu = v
                step = 1
            elif step == 1:
                cur = resolve_key(p)
                v = input(f"API Key baru [{mask(cur)}] (Enter skip / 'back' ulang URL): ").strip()
                if v.lower() in BACK:
                    step = 0
                    continue
                nk = v
                step = 2
        if step == -1:
            continue
        if nu:
            p["base_url"] = nu
        if nk:
            ke = p.get("key_env") or key_env_name(p.get("base_url", ""), pid)
            p["key_env"] = ke
            p.pop("api_key", None)
            set_env(ke, nk)
            out(f"{G}[OK] API key baru disimpan ke {ENVF} sebagai {ke}{X}")
        sync_pid(state, pid)
        save_cfg(state)
        return


def del_p(state):
    provs = state["providers"]
    pid = pick_p(provs)
    if pid and input(f"Hapus '{pid}'? ketik 'y' untuk lanjut: ").strip().lower() == "y":
        p = find_p(provs, pid)
        ke = p.get("key_env") if p else None
        state["providers"] = [x for x in provs if pname(x) != pid]
        del_pmode(pid)
        save_cfg(state)
        out(f"{G}[OK] '{pid}' dihapus dari config.{X}")
        if ke:
            out(f"{D}     Variabel {ke} tetap ada di .env (dihapus manual bila perlu).{X}")


def del_models(state):
    provs = state["providers"]
    while True:
        pid = pick_p(provs)
        if not pid:
            return
        p = find_p(provs, pid)
        ms = pmodels(p)
        if not ms:
            out(f"{Y}[!] Provider '{pid}' belum memiliki model.{X}")
            continue
        ids = list(ms.keys())
        out(f"\n{C}--- Hapus Model pada '{pid}' ({len(ids)} model) ---{X}")
        for i, mid in enumerate(ids, 1):
            out(f"  [{i:>3}] {mid}")
        out("Ketik nomor model yang ingin dihapus (contoh: 1,3,5-7), 'all', atau '0/back':")
        raw = input("Pilihan model: ").strip().lower()
        if raw in BACK:
            continue
        targets = parse_range(raw, ids)
        if not targets:
            out(f"{R}[!] Tidak ada model yang dipilih.{X}")
            continue
        if input(f"Hapus {len(targets)} model dari '{pid}'? (y/N): ").strip().lower() != "y":
            continue
        for mid in targets:
            ms.pop(mid, None)
        remaining = list(ms.keys())
        was_auto = get_pmode(pid).get("mode", "auto") == "auto"
        set_pmode(pid, "custom", remaining)
        if p.get("model") not in remaining:
            p["model"] = remaining[0] if remaining else ""
            out(f"{Y}[*] Model default '{pid}' diubah ke '{p.get('model') or '-'}'.{X}")
        save_cfg(state)
        out(f"{G}[OK] {len(targets)} model dihapus dari '{pid}'. Tersisa {len(remaining)} model.{X}")
        if was_auto:
            out(f"{Y}[*] Mode '{pid}' diubah ke Custom agar model yang dihapus tidak masuk lagi saat sync.{X}")
        return


def set_default_model(state):
    provs = state["providers"]
    pdf = state["data"].get("model") if isinstance(state.get("data"), dict) else None
    default_model = pdf.get("default") if isinstance(pdf, dict) else pdf
    while True:
        pid = pick_p(provs, "Pilih provider untuk dijadikan model aktif [0/back]: ")
        if not pid:
            return
        p = find_p(provs, pid)
        ms = list(pmodels(p).keys())
        if not ms:
            out(f"{Y}[!] Jalankan Sync dulu untuk '{pid}'.{X}")
            continue
        out(f"\n{C}--- Pilih Model Default ({pid}) ---{X}")
        for i, mid in enumerate(ms, 1):
            star = "*" if mid == default_model else " "
            out(f"  [{i:>3}] {star} {mid}")
        out("Ketik nomor model, atau '0/back' batal:")
        raw = input("Pilihan: ").strip().lower()
        if raw in BACK:
            continue
        chosen = parse_range(raw, ms, allow_all=False)
        if len(chosen) != 1:
            out(f"{R}[!] Pilih tepat satu model.{X}")
            continue
        mdl = chosen[0]
        p["model"] = mdl
        save_cfg(state)
        out(f"{G}[OK] Model default '{pid}' di-set ke '{mdl}'.{X}")
        out(f"{D}     Aktifkan sebagai model sesi dengan: hermes config set model.default '{mdl}'{X}")
        out(f"{D}     atau di sesi berjalan: /model {mdl}{X}")
        return


# ---------------------------------------------------------------------------
# Rules file (AGENTS.md / .hermes.md)
# ---------------------------------------------------------------------------

RULES_TEMPLATE = """# agents.md

## Aturan Umum
- Jawab ringkas, jelas, dan langsung ke inti.
- Jelaskan rencana sebelum mengubah banyak file.
- Jangan ubah kredensial atau hapus data penting tanpa konfirmasi.
- Utamakan verifikasi nyata (jalankan perintah) daripada klaim.
"""

# Urutan nama file aturan yang benar-benar dibaca Hermes
# (lihat hermes-agent/agent/prompt_builder.py::_agents_md_candidates).
# Per direktori, nama pertama yang ADA dan TIDAK KOSONG yang dipakai.
RULES_NAMES = ("AGENTS.override.md", "AGENTS.md", "agents.md")
RULES_NAMES_EXTRA = ("CLAUDE.md", "claude.md", ".hermes.md")


def rules_dirs():
    """Direktori yang dipindai, sesuai rantai direktori Hermes.

    Hermes membaca file aturan dari root proyek/git sampai cwd, jadi kita
    mulai dari cwd lalu naik ke atas (maks 4 level) — bukan hanya cwd.
    """
    dirs = []
    cur = os.path.abspath(os.getcwd())
    for _ in range(5):
        if cur not in dirs:
            dirs.append(cur)
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    # Home juga dipakai Hermes sebagai lokasi global
    home = os.path.abspath(HOME)
    if home not in dirs:
        dirs.append(home)
    return dirs


def _rules_files_in(directory):
    """Cari file aturan di satu direktori, urut sesuai prioritas Hermes."""
    found = []
    for name in RULES_NAMES + RULES_NAMES_EXTRA:
        path = os.path.join(directory, name)
        if os.path.isfile(path):
            found.append(path)
    return found


def _normalize(path):
    """Samakan bentuk path: resolve symlink (macOS /var -> /private/var) + realpath.

    Hermes sendiri memakai Path.resolve() saat memindai, jadi tool harus
    membandingkan path dalam bentuk yang sama.
    """
    return os.path.realpath(os.path.abspath(os.path.expanduser(str(path))))


def find_rules():
    """Semua file aturan yang ditemukan, diurutkan dari yang paling relevan."""
    found = []
    seen = set()
    candidates = []

    # 1) Yang dicatat tool sebelumnya (termasuk custom path)
    candidates.extend(_saved_rules_paths())

    # 2) Rantai direktori cwd -> atas, plus home
    for d in rules_dirs():
        candidates.extend(_rules_files_in(d))

    # 3) Lokasi global Hermes
    candidates.append(os.path.join(HOME, "AGENTS.md"))
    candidates.append(os.path.join(HOME, "agents.md"))

    for p in candidates:
        ap = _normalize(p)
        if os.path.isfile(ap) and ap not in seen:
            seen.add(ap)
            found.append(ap)
    return found


def _saved_rules_paths():
    try:
        with open(SFILE) as f:
            d = json.load(f)
        ps = d.get("rules_paths") or []
        return ps if isinstance(ps, list) else []
    except Exception:
        return []


def save_rules_path(path):
    st = load_settings()
    ps = st.get("rules_paths")
    if not isinstance(ps, list):
        ps = []
    if path not in ps:
        ps.append(path)
    st["rules_paths"] = ps
    save_settings(st)


def pick_new_rules():
    home_dir = os.path.abspath(HOME)
    cwd_dir = os.path.abspath(os.getcwd())
    # Hermes membaca ketiganya; agents.md huruf kecil adalah konvensi yang
    # dipakai di mesin ini, jadi dijadikan pilihan utama.
    g_lower = os.path.join(home_dir, "agents.md")
    g_upper = os.path.join(home_dir, "AGENTS.md")
    l_lower = os.path.join(cwd_dir, "agents.md")
    out(f"\nPilih lokasi file aturan (Hermes membaca semuanya):\n"
        f"  [1] Home            : {g_lower}\n"
        f"  [2] Folder saat ini : {l_lower}\n"
        f"  [3] Home (AGENTS.md huruf besar) : {g_upper}\n"
        f"  [4] Custom path\n"
        f"  [0] Kembali (atau ketik 'back')")
    c = input("Pilih [0-4]: ").strip().lower()
    if c in BACK:
        return None
    if c == "1":
        return g_lower
    if c == "2":
        return l_lower
    if c == "3":
        return g_upper
    if c == "4":
        raw = input("Masukkan path folder atau file (atau 'back'): ").strip()
        if not raw or raw.lower() in BACK:
            return None
        cp = os.path.abspath(os.path.expanduser(raw))
        return cp if cp.lower().endswith(".md") else os.path.join(cp, "agents.md")
    out(f"{R}[!] Pilihan tidak valid.{X}")
    return None


def rules_init():
    path = pick_new_rules()
    if not path:
        return
    if os.path.exists(path) and input(f"{path} sudah ada. Timpa? (y/N): ").strip().lower() != "y":
        return
    try:
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(RULES_TEMPLATE)
    except OSError as e:
        out(f"{R}[ERR] Gagal menulis {path}: {e}{X}")
        return
    save_rules_path(path)
    out(f"{G}[OK] File aturan dipasang di: {path}{X}")


def install_nano():
    termux = "com.termux" in os.environ.get("PREFIX", "")
    pre = "" if (termux or os.geteuid() == 0 or not shutil.which("sudo")) else "sudo "
    if termux and shutil.which("pkg"):
        cmd = "pkg install -y nano"
    elif sys.platform == "darwin" and shutil.which("brew"):
        cmd = "brew install nano"
    elif shutil.which("apt-get"):
        cmd = f"{pre}apt-get update && {pre}apt-get install -y nano"
    elif shutil.which("pacman"):
        cmd = f"{pre}pacman -Sy --noconfirm nano"
    elif shutil.which("dnf"):
        cmd = f"{pre}dnf install -y nano"
    elif shutil.which("apk"):
        cmd = f"{pre}apk add --no-cache nano"
    else:
        return False
    return subprocess.call(cmd, shell=True) == 0


def pick_editor():
    for e in (os.environ.get("EDITOR"), os.environ.get("VISUAL"), "nano", "vim", "vi"):
        if e and shutil.which(e):
            return e
    return None


def rules_edit():
    found = find_rules()
    if not found:
        out(f"\n{R}Jalankan menu 'Pasang file aturan' terlebih dahulu.{X}")
        return
    if len(found) == 1:
        path = found[0]
    else:
        out("\nFile aturan ditemukan di:")
        for i, fpath in enumerate(found, 1):
            out(f"  [{i}] {fpath}")
        out("  [0] Kembali (atau ketik 'back')")
        raw = input("Pilih nomor [0/back kembali]: ").strip().lower()
        if raw in BACK:
            return
        try:
            idx = int(raw) - 1
            if not (0 <= idx < len(found)):
                raise ValueError
            path = found[idx]
        except Exception:
            out(f"{R}[!] Pilihan tidak valid.{X}")
            return
    ed = pick_editor()
    if not ed:
        out(f"{Y}[*] Tidak ada editor terpasang, mencoba memasang nano...{X}")
        if install_nano() and shutil.which("nano"):
            ed = "nano"
        else:
            out(f"{R}[ERR] Gagal memasang editor. Edit manual: {path}{X}")
            return
    subprocess.call([ed, path])


# ---------------------------------------------------------------------------
# Update mandiri (cek versi terbaru + pasang)
# ---------------------------------------------------------------------------

UPDATE_URL = (
    os.environ.get("HERMES_TOOLS_UPDATE_URL")
    or "https://raw.githubusercontent.com/mrhan55/Hermes-Tools/main/hermes-tools.py"
)
UPDATE_INSTALLER = (
    "https://raw.githubusercontent.com/mrhan55/Hermes-Tools/main/install.sh"
)

# Cache hasil cek versi agar banner tidak menembak jaringan tiap render.
_UPDATE_CACHE = {"checked_at": 0.0, "latest": None}
UPDATE_CACHE_TTL = 6 * 3600  # detik


def _parse_version(text):
    """'1.0.0' -> (1, 0, 0); None bila tidak bisa diparse."""
    m = re.search(r"(\d+)\.(\d+)\.(\d+)", str(text or ""))
    return tuple(int(x) for x in m.groups()) if m else None


def fetch_latest_version(force=False):
    """Ambil nomor versi terbaru dari repo.

    Hasil di-cache selama UPDATE_CACHE_TTL agar banner tidak memanggil jaringan
    terus-menerus. Mengembalikan None bila gagal (offline/rate limit) — kegagalan
    jaringan tidak pernah dianggap error.
    """
    now = time.time()
    if not force and (now - _UPDATE_CACHE["checked_at"]) < UPDATE_CACHE_TTL:
        return _UPDATE_CACHE["latest"]
    latest = None
    try:
        req = urllib.request.Request(
            UPDATE_URL,
            headers={"User-Agent": f"hermes-tools/{VERSION}", "Cache-Control": "no-cache"},
        )
        with urllib.request.urlopen(req, timeout=min(get_timeout(), 15)) as r:
            head = r.read(8192).decode("utf-8", "replace")
        m = re.search(r'VERSION\s*=\s*["\']([^"\']+)["\']', head)
        if m:
            latest = m.group(1)
    except Exception:
        latest = None
    _UPDATE_CACHE["checked_at"] = now
    _UPDATE_CACHE["latest"] = latest
    return latest


def latest_available(force=False):
    """Versi lebih baru yang tersedia, atau None bila sudah terbaru/tak diketahui."""
    latest = fetch_latest_version(force=force)
    if not latest:
        return None
    cur_v, new_v = _parse_version(VERSION), _parse_version(latest)
    if not (cur_v and new_v):
        return None
    return latest if new_v > cur_v else None


def self_update(auto=False):
    """Unduh versi terbaru lalu ganti file yang sedang berjalan (atomik)."""
    target = os.path.realpath(__file__)
    latest = fetch_latest_version(force=True)
    if not latest:
        out(f"{R}[ERR] Tidak bisa mengambil versi terbaru. Cek koneksi internet.{X}")
        return False
    cur, new = _parse_version(VERSION), _parse_version(latest)
    if cur and new and new <= cur:
        out(f"{G}[OK] Sudah versi terbaru (v{VERSION}). Tidak ada yang diubah.{X}")
        return True

    out(f"{C}[*] Mengunduh v{latest} ...{X}")
    try:
        req = urllib.request.Request(
            UPDATE_URL, headers={"User-Agent": f"hermes-tools/{VERSION}"}
        )
        with urllib.request.urlopen(req, timeout=get_timeout()) as r:
            body = r.read()
        if not body or b"VERSION" not in body:
            out(f"{R}[ERR] Unduhan tidak valid (file kosong/rusak). Dibatalkan.{X}")
            return False
        tmp = target + ".new"
        with open(tmp, "wb") as f:
            f.write(body)
        os.chmod(tmp, 0o755)
        shutil.copy2(target, target + ".bak")
        os.replace(tmp, target)
    except PermissionError:
        out(f"{R}[ERR] Tidak punya izin menulis ke {target}.{X}")
        out(f"{D}    Jalankan ulang installer (butuh sudo):{X}")
        out(f"{D}    curl -4fsSL {UPDATE_INSTALLER} | bash{X}")
        return False
    except Exception as e:
        out(f"{R}[ERR] Gagal update: {type(e).__name__}: {e}{X}")
        try:
            os.remove(target + ".new")
        except OSError:
            pass
        return False

    _UPDATE_CACHE["latest"] = latest
    out(f"{G}[OK] Berhasil diperbarui: v{VERSION} → v{latest}{X}")
    out(f"{D}    File lama disimpan: {target}.bak{X}")
    out(f"{D}    Tekan Enter untuk memuat ulang dengan versi {latest}.{X}")
    pause("\nTekan Enter untuk memuat ulang...")
    restart_self(target)
    return True


def restart_self(target=None):
    """Jalankan ulang proses ini agar kode baru (hasil update) benar-benar dipakai.

    Tanpa ini, program yang sedang berjalan tetap memakai kode lama di memori
    sehingga banner masih menampilkan versi lama dan fitur baru belum aktif.
    """
    exe = target or os.path.realpath(__file__)
    argv = [sys.executable, exe] + sys.argv[1:]
    try:
        os.execv(sys.executable, argv)
    except Exception as e:
        out(f"{Y}[!] Gagal memuat ulang otomatis ({e}).{X}")
        out(f"{D}    Tutup lalu jalankan lagi: {exe}{X}")
        return False


def update_menu():
    """Menu [U]: cek update, lalu tawarkan pasang atau tunda."""
    out(f"\n{C}--- Cek Pembaruan ---{X}")
    out(f"Versi terpasang : {W}v{VERSION}{X}")
    out(f"{D}Menghubungi server...{X}")
    latest = latest_available(force=True)

    if latest is None:
        if fetch_latest_version(force=False) is None:
            out(f"{R}[ERR] Tidak bisa cek versi. Periksa koneksi internet.{X}")
        else:
            out(f"{G}[OK] Kamu sudah memakai versi terbaru (v{VERSION}).{X}")
        pause()
        return

    out(f"Versi tersedia  : {Y}v{latest}{X}")
    out("")
    out("  [1] Update sekarang")
    out("  [2] Nanti saja")
    raw = input("Pilih [1-2 / 0 kembali]: ").strip().lower()
    if raw in BACK or raw == "2":
        out(f"{D}Update ditunda. Kamu akan diingatkan lagi lain waktu.{X}")
        pause()
        return
    if raw != "1":
        out(f"{R}[!] Pilihan tidak valid, update dibatalkan.{X}")
        pause()
        return
    # self_update() menangani jeda Enter + restart ke versi baru sendiri.
    self_update()


# ---------------------------------------------------------------------------
# Banner & main loop
# ---------------------------------------------------------------------------

# Lebar tampilan dipusatkan di satu tempat agar garis, box, dan teks sejajar.
BOX_W = 58          # lebar dalam box (tanpa border kiri/kanan)
RULE_W = BOX_W + 2  # garis horizontal = lebar total box (border + isi)


# Logo pixel 3-baris. Glyph diambil dari font OpenCode-Tools (yang sudah
# terbukti rapi) lalu dilengkapi H/M/R dengan pola yang sama, supaya bentuk
# T, S, O, L, E konsisten. Tiap huruf 6 kolom, jarak 1 spasi.
_LOGO_GLYPHS = {
    "C": ["▄▀▀▀▀", "█    ", "▀▄▄▄▄"],
    "D": ["█▀▀▀▄", "█   █", "█▄▄▄▀"],
    "E": ["█▀▀▀▀", "█▀▀▀ ", "█▄▄▄▄"],
    "H": ["█   █", "█▀▀▀█", "█   █"],
    "L": ["█    ", "█    ", "█▄▄▄▄"],
    "M": ["█▄ ▄█", "█ ▀ █", "█   █"],
    "N": ["█▄  █", "█ ▀▄█", "█   █"],
    "O": ["▄▀▀▀▄", "█   █", "▀▄▄▄▀"],
    "P": ["█▀▀▀▄", "█▄▄▄▀", "█    "],
    "R": ["█▀▀▀▄", "█▄▄▀ ", "█  ▀▄"],
    "S": ["▄▀▀▀▀", "▀▀▀▄▄", "▄▄▄▄▀"],
    "T": ["▀▀▀▀▀", "  █  ", "  █  "],
}
LOGO_CY = 3


def _logo_rows(text):
    """Render teks jadi blok 3 baris; tiap kata dipisah 1 baris kosong."""
    rows = []
    for w in text.split():
        block = [""] * LOGO_CY
        for i, ch in enumerate(w):
            g = _LOGO_GLYPHS.get(ch)
            if not g:
                continue
            # Glyph sudah 6 kolom; separator 1 spasi, kecuali huruf terakhir.
            sep = "" if i == len(w) - 1 else " "
            for r in range(LOGO_CY):
                block[r] += g[r] + sep
        rows.extend(b.rstrip() for b in block)
        rows.append("")  # 1 baris kosong antar kata
    while rows and rows[-1] == "":
        rows.pop()
    return rows


def _term_width():
    try:
        return shutil.get_terminal_size((80, 24)).columns
    except Exception:
        return 80


def logo(title, width=0, right_tag="by NETMEDIA"):
    """Logo pixel 3-baris rata kiri; `right_tag` di kanan baris terbawah.

    Sesuai panduan: tepat 2 spasi setelah huruf terakhir, bukan dijejalkan
    ke ujung kanvas — sehingga lebar baris bawah = lebar TOOLS + 2 + tag.
    """
    rows = _logo_rows(title)
    if not rows:
        return []
    rows[-1] = rows[-1] + "  " + right_tag
    return rows


def box(title, items, width=BOX_W):
    out(f"{B}╔{'═' * width}╗{X}")
    out(f"{B}║{X} {C}{title.ljust(width - 2)}{X} {B}║{X}")
    out(f"{B}╠{'═' * width}╣{X}")
    for it in items:
        vis = len(_strip_ansi(it))
        out(f"{B}║{X} {W}{it}{' ' * max(0, width - 2 - vis)}{X} {B}║{X}")
    out(f"{B}╚{'═' * width}╝{X}")


def banner(state):
    provs = state["providers"]
    t = get_timeout()
    n_mod = sum(len(pmodels(p)) for p in provs)
    new_ver = latest_available()
    sep = "─" * RULE_W
    out()
    for line in logo("HERMES TOOLS"):
        out(f"{W}{line}{X}")
    out(f"{B}{sep}{X}")
    out(f"{W}{'Hermes Tools — Unofficial Helper CLI'.center(RULE_W)}{X}")
    out(f"{B}{sep}{X}")
    out(f" {C}Host   :{X} {socket.gethostname()} (v{VERSION})")
    out(f" {C}Hermes :{X} {HOME}")
    out(f" {C}Status : {X}{len(provs)} Provider | {n_mod} Model")
    if new_ver:
        out(f" {Y}Update : versi {new_ver} tersedia! Pilih [U] untuk memperbarui{X}")
    out(f" {C}GitHub :{X} https://github.com/mrhan55")
    out(f"{B}{sep}{X}")
    box("CPS (Custom Provider Setting)", [
        f"[A] Atur Timeout Sync (Aktif: {Y}{t}s{W})",
        "[1] Sync Semua Provider",
        "[2] Sync Satu Provider",
        "[3] Tambah Provider Baru",
        "[4] Update URL / API Key (auto-sync)",
        "[5] Hapus Provider",
        "[6] Hapus Model",
        "[7] Lihat Daftar Provider & Model",
        "[8] Set Model Default Provider",
    ])
    box("agents Setting", [
        "[9] Pasang file aturan (pengguna baru)",
        "[E] Edit file aturan (auto-cek editor)",
        "[U] Cek & pasang update",
        "[0] Keluar",
    ])


def clear_screen():
    """Bersihkan layar agar menu utama tidak menumpuk dengan output sebelumnya.

    Nonaktif bila NO_COLOR / HERMES_TOOLS_NO_CLEAR diset, atau saat output
    dialihkan ke pipe/file (bukan terminal interaktif).
    """
    if os.environ.get("HERMES_TOOLS_NO_CLEAR") or os.environ.get("NO_COLOR"):
        return
    if not sys.stdout.isatty():
        return
    try:
        # ANSI: pindah kursor ke kiri-atas + hapus layar + hapus scrollback
        sys.stdout.write("\033[H\033[2J\033[3J")
        sys.stdout.flush()
    except Exception:
        pass


def pause(prompt="\nTekan Enter untuk kembali ke menu utama..."):
    """Tahan layar supaya pengguna sempat membaca hasil (log sync, daftar, dsb)."""
    try:
        input(prompt)
    except (EOFError, KeyboardInterrupt):
        out()


def main():
    if not os.path.exists(CFG):
        out(f"{Y}[!] config.yaml tidak ditemukan di {CFG}{X}")
        out(f"{D}    Set HERMES_HOME bila instalasi berada di folder lain.{X}")
    while True:
        try:
            state = load_cfg()
        except Exception as e:
            out(f"{R}[ERR] Gagal membaca {CFG}: {e}{X}")
            return 1
        clear_screen()
        banner(state)
        try:
            c = input(f"{Y}Pilih menu [A, E, U, 0-9]: {X}").strip().lower()
        except EOFError:
            # stdin habis (mis. pipa/terminal ditutup) — keluar dengan rapi.
            out()
            return 0
        provs = state["providers"]
        try:
            if c == "a":
                set_timeout()
            elif c == "u":
                update_menu()
            elif c == "1":
                changed = False
                for p in list(provs):
                    if sync_pid(state, pname(p)):
                        changed = True
                if changed:
                    save_cfg(state)
                pause()  # biar log hasil sync sempat dibaca
            elif c == "2":
                pid = pick_p(provs)
                if pid and sync_pid(state, pid):
                    save_cfg(state)
                if pid:
                    pause()  # tampilkan hasil sync satu provider
            elif c == "3":
                add_p(state)
            elif c == "4":
                update_p(state)
            elif c == "5":
                del_p(state)
            elif c == "6":
                del_models(state)
            elif c == "7":
                detail_p(provs)
            elif c == "8":
                set_default_model(state)
            elif c == "9":
                rules_init()
            elif c == "e":
                rules_edit()
            elif c == "0":
                return 0
            else:
                out(f"{R}[!] Menu tidak dikenal: {c}{X}")
                pause()
        except KeyboardInterrupt:
            out(f"\n{D}(dibatalkan){X}")
        except Exception as e:
            out(f"{R}[ERR] {type(e).__name__}: {e}{X}")
            pause()


if __name__ == "__main__":
    argv = sys.argv[1:]
    if argv and argv[0] in ("-h", "--help"):
        out(__doc__)
        sys.exit(0)
    if argv and argv[0] in ("-V", "--version"):
        out(f"hermes-tools {VERSION}")
        sys.exit(0)
    if argv and argv[0] in ("-u", "--update", "update"):
        sys.exit(0 if self_update() else 1)
    if argv and argv[0] in ("-c", "--check-update", "check-update"):
        latest = latest_available(force=True)
        if latest:
            out(f"Versi baru tersedia: v{latest} (terpasang v{VERSION})")
            sys.exit(1)
        out(f"Sudah versi terbaru (v{VERSION})"
            if fetch_latest_version() else "Tidak bisa cek versi (offline?)")
        sys.exit(0)
    sys.exit(main() or 0)
