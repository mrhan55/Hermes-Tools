# Changelog

Semua perubahan penting pada proyek ini didokumentasikan di file ini.
Format mengikuti [Keep a Changelog](https://keepachangelog.com/) dan
[Semantic Versioning](https://semver.org/lang/id/).

## [1.0.7] - 2026-12-09

### Diperbaiki

- **Sync merusak `config.yaml`** (laporan pengguna 2026-12-09): config jadi tidak
  bisa dimuat Hermes setelah sync. Tiga lapis perbaikan:
  1. Parser internal diperketat — flow mapping/sequence dan string yang tidak
     ditutup kini ditolak, baris yang tidak dikenali melempar `YamlError`
     (sebelumnya diam-diam dilewati), dan baris tersisa setelah parsing dianggap
     error, bukan diabaikan.
  2. **Validasi sebelum menulis**: kandidat hasil tulis divalidasi penuh dengan
     `yaml_load` sebelum backup dan `os.replace`. YAML invalid tidak pernah lagi
     menggantikan config utuh; backup `.bak` hanya dibuat setelah validasi lolos.
  3. `_find_block` mengenali sequence item tanpa indent (`- name:` di kolom 0)
     sebagai bagian blok `custom_providers`, jadi blok tidak terpotong di tengah
     dan tidak menyisakan list ganda.
- Tab di file aturan/konfigurasi tetap ditolak sebagai indentasi — jelas di
  error, bukan rusak diam-diam.

### Catatan

- Test baru `tests/test_config_safety.py` (4 test: roundtrip indentless 3×,
  backup hanya setelah validasi, input invalid ditolak, kandidat invalid ditolak
  sebelum menyentuh backup). Total **32 test**.

## [1.0.6] - 2026-12-07

### Diperbaiki

- **Setelah update, layar kosong lalu kembali ke menu versi lama.** Dua sebab:
  1. `update_menu()` hanya memanggil `self_update()` lalu kembali ke menu loop,
     sehingga proses tetap memakai kode lama di memori. Sekarang `self_update()`
     yang mengurus jeda Enter + restart ke versi baru.
  2. Bila stdin habis, `input()` di menu utama melempar `EOFError` dan proses
     mati tanpa pesan — tampak seperti "hilang begitu saja". Sekarang
     `EOFError` ditangani dan tool keluar dengan rapi.
- Alur update kini utuh: log unduhan tetap terlihat → `Tekan Enter untuk memuat
  ulang` → proses restart → **banner versi baru muncul**.
- Pesan "sudah versi terbaru", "update ditunda", dan "pilihan tidak valid" juga
  berhenti sejenak agar terbaca sebelum layar dibersihkan.

### Catatan

- 2 test baru: penanganan `EOFError` dan `restart_self`. Total 30 test.

## [1.0.5] - 2026-12-07

### Diperbaiki

- **Setelah update, tool tetap memakai versi lama di memori.** Proses yang
  sedang berjalan masih menjalankan kode v1.0.3, sehingga banner tetap
  menampilkan versi lama dan fitur baru (auto-clear) belum aktif — persis
  seperti yang dilaporkan: `Host : Hermes-Agent (v1.0.3)` padahal update ke
  v1.0.4 sudah "berhasil".
- Sekarang setelah unduhan selesai muncul jeda `Tekan Enter untuk memuat ulang`
  (sama seperti menu [1], [2], dan [7]), lalu proses **menjalankan ulang
  dirinya sendiri** lewat `os.execv` sehingga versi baru langsung dipakai.
- Bila `execv` gagal (mis. interpreter hilang), ditampilkan pesan dan perintah
  manual — tidak crash.

### Catatan

- 2 test baru untuk `restart_self` (memanggil `execv` dengan argumen benar, dan
  menangani kegagalan). Total 28 test.

## [1.0.4] - 2026-12-07

### Ditambahkan

- **Auto-clear layar.** Menu utama sekarang dibersihkan sebelum digambar ulang,
  jadi output sebelumnya tidak lagi menumpuk dan mendorong banner keluar layar.
  Bisa dinonaktifkan dengan `HERMES_TOOLS_NO_CLEAR=1` atau `NO_COLOR=1`;
  otomatis tidak aktif bila output dialihkan ke pipe/file.
- **Menu [1] dan [2] berhenti sejenak** (`Tekan Enter untuk kembali ke menu
  utama...`) setelah selesai, supaya log hasil sync sempat dibaca — sama seperti
  menu [7]. Sebelumnya log langsung tertimpa banner baru.
- Menu lain (tambah/ubah/hapus provider, timeout, aturan) langsung kembali ke
  menu utama dengan layar bersih.
- Pesan error dan pilihan menu tidak dikenal juga berhenti sejenak agar terbaca.

### Catatan

- Tiga test baru untuk `clear_screen` dan `pause` (non-tty, env penonaktif,
  dan EOF). Total 26 test.
- Tidak ada perubahan format config, lokasi file, atau cara kerja provider.

## [1.0.3] - 2026-12-07

### Diperbaiki

- **Tata letak banner dirapikan** agar semua elemen sejajar dalam satu lebar:
  - Garis horizontal, baris judul, dan kedua box menu kini memakai lebar yang
    sama (60 kolom). Sebelumnya garis 50 kolom sementara box 58 sehingga
    terlihat tidak rata.
  - **Logo ditulis ulang** dengan font blok berukuran seragam. Logo lama
    87–88 kolom sehingga berantakan di terminal sempit.
  - Kata **"TOOLS" tidak lagi muncul dua kali** (dulu ada di logo dan di
    subtitle sekaligus). Logo sekarang hanya `HERMES`; judul lengkap ada di
    baris subtitle.
  - `by NETMEDIA` ditempatkan di kanan baris terbawah logo, tidak lagi
    menempel acak di tengah.
- **Logo adaptif**: bila terminal lebih sempit dari logo, otomatis turun ke
  satu baris teks biasa alih-alih terpotong.
- Lebar tampilan dipusatkan pada satu konstanta (`BOX_W` / `RULE_W`) agar
  perubahan ke depan tetap konsisten.
- `_strip_ansi` yang hilang didefinisikan ulang (sempat menyebabkan
  `NameError` saat menggambar box).

### Catatan

- Tidak ada perubahan pada cara kerja provider, config, atau file aturan.

## [1.0.2] - 2026-12-07

### Diperbaiki

- **Deteksi file aturan (`[E]` Edit & `[9]` Pasang) tidak menemukan `agents.md`.**
  Tool hanya mencari `AGENTS.md` huruf besar, padahal Hermes membaca tiga nama
  dengan prioritas tertentu: `AGENTS.override.md` → `AGENTS.md` → `agents.md`
  (lihat `hermes-agent/agent/prompt_builder.py::_agents_md_candidates`).
  Akibatnya `[E]` menampilkan "Jalankan menu Pasang file aturan dulu" meskipun
  file sudah ada — misalnya `/root/agents.md`.
- **Pemindaian kini mengikuti rantai direktori Hermes**: dari folder kerja
  sekarang lalu naik ke direktori induk, ditambah Home. Sebelumnya hanya cwd
  dan Home, sehingga file di direktori induk terlewat.
- `CLAUDE.md`, `claude.md`, dan `.hermes.md` ikut dikenali.
- Template yang dibuat lewat `[9]` kini memakai nama `agents.md` (huruf kecil)
  agar konsisten dengan konvensi yang dipakai Hermes di mesin ini.
- Path yang pernah dipilih lewat wizard custom disimpan dan ikut dipindai
  pada pengecekan berikutnya.

### Diubah

- **Logo banner diseragamkan** dengan OpenCode Tools (gaya blok penuh), plus
  baris `GitHub` pada header.
- Lebar banner disamakan menjadi 50 kolom agar konsisten di semua terminal.

### Catatan

- 5 test baru untuk deteksi file aturan (huruf kecil, huruf besar, override,
  direktori induk, dan nama template). Total 23 test.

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
