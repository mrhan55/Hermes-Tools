# Changelog

Semua perubahan penting pada proyek ini didokumentasikan di file ini.
Format mengikuti [Keep a Changelog](https://keepachangelog.com/) dan
[Semantic Versioning](https://semver.org/lang/id/).

## [1.0.1] - 2026-12-07

### Ditambahkan

- **Pembaruan mandiri (self-update)** — tidak perlu lagi membuka GitHub atau
  menjalankan ulang installer untuk mendapat versi terbaru:
  - Menu **[U] Cek & pasang update** di menu utama.
  - **Notifikasi otomatis di banner** saat versi baru tersedia
    (`Update : versi X.Y.Z tersedia! Pilih [U]`).
  - Alur interaktif: setelah versi baru ditemukan, pengguna memilih
    **[1] Update sekarang** atau **[2] Nanti saja**.
  - Flag CLI: `--update` (pasang langsung) dan `--check-update`
    (cek saja, exit code `1` bila ada versi baru — berguna untuk skrip).
- Pergantian file bersifat **atomik** (`os.replace`) dan versi lama disimpan
  sebagai `.bak`, jadi update yang gagal tidak merusak instalasi.
- Bila tidak punya izin tulis ke lokasi script, tool menampilkan perintah
  installer sebagai jalan keluar alih-alih gagal diam-diam.

### Catatan

- Cek versi di-cache 6 jam agar banner tidak memanggil jaringan terus-menerus.
- Kegagalan jaringan **tidak pernah** dianggap error; tool tetap berjalan normal.
- Lokasi file dan format config tidak berubah — pembaruan dari v1.0.0 aman.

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
