# Changelog

Semua perubahan penting pada proyek ini didokumentasikan di file ini.
Format mengikuti [Keep a Changelog](https://keepachangelog.com/) dan
[Semantic Versioning](https://semver.org/lang/id/).

## [1.0.0] - 2026-12-07

Rilis publik pertama.

### Ditambahkan

- **CPS (Custom Provider Setting)** untuk `custom_providers` di `~/.hermes/config.yaml`:
  - `[A]` atur timeout sync (default 45 detik).
  - `[1]` sync semua provider, `[2]` sync satu provider.
  - `[3]` wizard tambah provider baru dengan navigasi `back` bertahap,
    pilihan `api_mode` (`chat_completions` / `codex_responses`), serta mode
    Auto Sync atau Custom Selection Model.
  - `[4]` update Base URL / API Key dengan auto-resync sesuai mode provider.
  - `[5]` hapus provider, `[6]` hapus model.
  - `[7]` lihat daftar provider & model (key dimaskir, status `.env` dicek).
  - `[8]` set model default per provider.
- **Rules Setting**: `[9]` pasang file aturan (`AGENTS.md` / `.hermes.md`),
  `[E]` edit dengan deteksi editor otomatis dan instalasi `nano` sesuai OS.
- Seleksi model rentang (`1,3,5-7`) dan kata kunci `all`.
- Log kegagalan sinkronisasi ke `~/.hermes/hermes-tools.log`.

### Keamanan

- API key tidak pernah ditulis ke `config.yaml`; disimpan di `~/.hermes/.env`
  (mode `600`) dan dirujuk melalui `key_env`.
- Nama variabel `key_env` unik per provider — hash menyertakan nama provider
  agar dua provider dengan host sama tidak saling menimpa key.
- Penulisan config bersifat bedah blok: hanya blok `custom_providers` yang
  ditulis ulang, section dan komentar lain tetap utuh.
- Backup `config.yaml.bak` dibuat setiap penyimpanan.
- Penulisan atomik melalui file sementara + `os.replace`.

### Catatan teknis

- Python 3 stdlib saja; tanpa dependensi eksternal dan tanpa PyYAML.
- Parser/dumper YAML internal mendukung block-mapping, block-sequence,
  flow-collection kosong (`{}`, `[]`), scalar bertanda kutip, dan bool/null.

## [Unreleased]

Tidak ada.
