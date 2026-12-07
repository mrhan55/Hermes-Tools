# Hermes Tools by NETMEDIA

Unofficial helper CLI untuk mengelola **Custom Provider (CPS)** dan **file aturan proyek** (`AGENTS.md` / `.hermes.md`) pada [Hermes Agent](https://github.com/NousResearch/hermes-agent).

<img width="682" height="698" alt="image" src="https://github.com/user-attachments/assets/59fcc89a-b8a0-4a14-a4ae-ff50dc4d3100" />


Versi Hermes dari [OpenCode-Tools](https://github.com/mrhan55/OpenCode-Tools) — fitur sama, tapi menyesuaikan skema Hermes yang berbeda:

| | OpenCode | Hermes |
|---|---|---|
| Config | `~/.config/opencode/opencode.json` (`provider` / `providers`) | `~/.hermes/config.yaml` (`custom_providers`) |
| Secret | inline `options.apiKey` | `~/.hermes/.env` via `key_env` |
| Aturan | `AGENTS.md` | `AGENTS.md`, `.hermes.md`, atau global `~/.hermes/AGENTS.md` |
| Model | dict `models` | dict `models` + `model` default per provider |

## Cara Update — Pengguna Baru & Lama

Tidak perlu buka GitHub. Tool memeriksa versi baru sendiri.

| Kamu | Yang dilakukan |
| --- | --- |
| **Pengguna baru** | Jalankan installer sekali — selalu memasang versi terbaru |
| **Pengguna lama (v1.0.0+)** | Buka tool → pilih menu **`[U]`** → klik **Update sekarang** |
| **Pengguna sangat lama (v0.x)** | Jalankan installer **sekali**, setelah itu bisa lewat menu `[U]` |

Installer selalu mengambil file terbaru dari branch `main`:

```bash
curl -4fsSL https://raw.githubusercontent.com/mrhan55/Hermes-Tools/main/install.sh | bash
```

Saat ada versi baru, banner otomatis memberi tahu:

```
Host   : namahost (v1.0.0)
Status : 5 Provider | 120 Model
Update : versi 1.0.1 tersedia! Pilih [U] untuk memperbarui
```

Pilih `[U]`, lalu tinggal pilih **Update sekarang** atau **Nanti saja**.
Data provider, API key, dan model **tidak tersentuh** — hanya file program yang
diganti, dengan backup `.bak` otomatis.

Rincian lengkap: [Update & Versi](#update--versi).

## Dukungan Sistem

Satu perintah instalasi untuk semuanya — installer mendeteksi OS otomatis:

- **Linux** (Proxmox LXC, Debian, Ubuntu, Arch, Fedora, Alpine)
- **Windows** (via WSL)
- **macOS** (Homebrew)
- **Android** (**Termux**)

Python 3 stdlib saja — tanpa PyYAML, tanpa `pip install`.

## Prasyarat

Hermes Agent sudah terpasang. Kalau belum:

```bash
curl -fsSL https://hermes-agent.nousresearch.com/install.sh | bash
```

## Instalasi Cepat

```bash
curl -4fsSL https://raw.githubusercontent.com/mrhan55/Hermes-Tools/main/install.sh | bash
```

Setelah selesai:

```bash
hermes-tools
```

> Instalasi manual juga bisa: unduh `hermes-tools.py`, `chmod +x`, lalu jalankan.
> Set `HERMES_HOME` bila instalasi Hermes berada di folder selain `~/.hermes`.

## Fitur Utama (v1.0.6)

### CPS (Custom Provider Setting)

- **[A] Atur Timeout Sync:** kustomisasi batas waktu sinkronisasi (default 45 detik).
- **[1] Sync Semua Provider & [2] Sync Satu Provider:** mengambil daftar model terbaru dari endpoint `/models`. Provider mode **Auto** langsung menyinkronkan semua model; mode **Custom** menawarkan _Use last customed model_, _Sync all_, _Pilih ulang custom model_, atau _Lewati_.
- **[3] Tambah Provider Baru:** wizard interaktif dengan navigasi `back` bertahap, pilihan `api_mode` (`chat_completions` / `codex_responses`), serta mode **Auto Sync** atau **Custom Selection Model** (pilih nomor/rentang seperti `1,3,5-7`).
- **[4] Update URL / API Key (auto-sync):** mengubah endpoint/key lalu otomatis re-sync sesuai mode provider.
- **[5] Hapus Provider:** menghapus provider beserta seluruh modelnya.
- **[6] Hapus Model:** menghapus model tertentu (otomatis beralih ke mode `Custom` agar model terhapus tidak masuk lagi saat sync), dan mengoreksi `model` default bila ikut terhapus.
- **[7] Lihat Daftar Provider & Model:** menampilkan provider, mode, URL, nama variabel key, status key di `.env`, model default, dan seluruh model.
- **[8] Set Model Default Provider:** memilih `model` default per provider, plus petunjuk perintah untuk menjadikannya model sesi.
- **Error Log:** kegagalan sinkronisasi dicatat ke `~/.hermes/hermes-tools.log`.
- **Auto-clear & jeda baca:** layar dibersihkan tiap kembali ke menu supaya output tidak menumpuk. Menu **[1]** dan **[2]** berhenti sejenak (`Tekan Enter ...`) agar log hasil sync sempat dibaca, sama seperti menu **[7]**. Lihat [Auto-Clear Layar](#auto-clear-layar).

### Auto-Clear Layar

Menu utama dibersihkan setiap kali digambar ulang, jadi output dari eksekusi
sebelumnya tidak menumpuk dan banner tidak terdorong keluar layar.

**Mematikan auto-clear** bila tidak diinginkan:

```bash
# khusus satu kali jalan
HERMES_TOOLS_NO_CLEAR=1 hermes-tools

# atau lewat NO_COLOR (sekaligus mematikan warna)
NO_COLOR=1 hermes-tools

# permanen untuk sesi shell
export HERMES_TOOLS_NO_CLEAR=1
hermes-tools
```

Auto-clear juga **otomatis tidak aktif** saat output dialihkan ke pipe atau file,
misalnya `hermes-tools > log.txt`, supaya berkas log tetap utuh tanpa karakter
escape.

### Update Mandiri

- **[U] Cek & pasang update:** memeriksa versi terbaru di repo. Bila ada, ditampilkan pilihan **Update sekarang** atau **Nanti saja**.
- **Notifikasi otomatis:** banner menampilkan `Update : versi X.Y.Z tersedia!` begitu versi baru terdeteksi — tidak perlu membuka GitHub.
- **CLI:** `hermes-tools --check-update` untuk cek saja (exit code `1` bila ada update) dan `hermes-tools --update` untuk memasang langsung.

## Update & Versi

Tidak perlu membuka GitHub untuk tahu ada versi baru. Tool memeriksanya sendiri.

### Kalau kamu pengguna baru

Cukup jalankan installer sekali:

```bash
curl -4fsSL https://raw.githubusercontent.com/mrhan55/Hermes-Tools/main/install.sh | bash
hermes-tools
```

Installer selalu mengambil file terbaru dari branch `main`, jadi yang terpasang
selalu versi terkini. Cek versi yang terpasang kapan saja:

```bash
hermes-tools --version
```

### Kalau kamu pengguna lama

Perbarui **dari dalam tool** — tanpa clone, tanpa buka GitHub:

```bash
hermes-tools
```

Kalau ada versi baru, banner langsung memberi tahu:

```
Host   : namahost (v1.0.0)
Status : 5 Provider | 120 Model
Update : versi 1.0.1 tersedia! Pilih [U] untuk memperbarui
```

Pilih **`[U]`**, lalu tool menampilkan pilihan:

```
--- Cek Pembaruan ---
Versi terpasang : v1.0.0
Versi tersedia  : v1.0.1

  [1] Update sekarang
  [2] Nanti saja
```

Pilih **1** untuk memasang, atau **2** kalau mau menundanya. Tidak ada paksaan —
tool akan mengingatkan lagi lain waktu.

### Cara lain lewat terminal

| Perintah | Fungsi |
| --- | --- |
| `hermes-tools` → `[U]` | Cek update, lalu pilih update atau tunda (interaktif) |
| `hermes-tools --check-update` | Cek saja. Exit code `1` bila ada versi baru, `0` bila sudah terbaru |
| `hermes-tools --update` | Langsung pasang versi terbaru |
| `hermes-tools --version` | Tampilkan versi terpasang |

Jalankan ulang installer juga tetap bisa, hasilnya sama:

```bash
curl -4fsSL https://raw.githubusercontent.com/mrhan55/Hermes-Tools/main/install.sh | bash
```

### Yang perlu diketahui

- **Pembaruan dari v1.0.0 ke atas aman** — format `config.yaml`, nama variabel
  `.env`, dan lokasi file tidak berubah. Tidak ada migrasi manual.
- **Data kamu tidak tersentuh.** Update hanya mengganti file program; provider,
  API key, dan model yang sudah dikonfigurasi tetap seperti sebelumnya.
- **Versi lama disimpan** sebagai `hermes-tools.py.bak` sebelum diganti, jadi
  selalu bisa dikembalikan bila ada masalah.
- **Pergantian file bersifat atomik**, sehingga update yang terputus di tengah
  (listrik mati, koneksi putus) tidak akan merusak instalasi.
- **Tanpa internet tetap jalan.** Kalau pengecekan versi gagal, tool hanya
  melewatinya dan tetap berfungsi normal — tidak ada error.
- **Hasil cek versi di-cache 6 jam** agar banner tidak terus-menerus memanggil
  jaringan. Pakai `--check-update` bila ingin memaksa cek ulang saat itu juga.

### Riwayat versi

Lihat [CHANGELOG.md](CHANGELOG.md) untuk rincian setiap rilis, atau
[halaman Releases](https://github.com/mrhan55/Hermes-Tools/releases) untuk
catatan pembaruan per versi.

### agents Setting

- **[9] Pasang file aturan (pengguna baru):** membuat template di Home (`~/agents.md`), folder saat ini, `~/AGENTS.md`, atau custom path.
- **[E] Edit file aturan (auto-cek editor):** mencari file aturan yang ada, memilih editor (`$EDITOR` → `nano` → `vim` → `vi`), dan memasang `nano` otomatis sesuai OS bila belum ada.

Hermes membaca **tiga nama** file aturan, dan tool ini memindai semuanya:

| Nama file | Prioritas |
| --- | --- |
| `AGENTS.override.md` | 1 (menang bila ada) |
| `AGENTS.md` | 2 |
| `agents.md` | 3 |

Pemindaian mengikuti **rantai direktori** seperti Hermes: dari folder kerja
sekarang lalu naik ke direktori induk (maks 4 level), ditambah Home. Jadi file
aturan di `/root/agents.md` tetap terdeteksi walaupun tool dijalankan dari
`/root/workspace/...`. `CLAUDE.md`, `claude.md`, dan `.hermes.md` juga dikenali.

## Keamanan Penulisan Config

`config.yaml` Hermes berisi ratusan baris komentar dan puluhan section. Tool ini **tidak** menulis ulang seluruh file:

1. Membaca hanya blok `custom_providers`.
2. Menulis ulang **blok itu saja**; section dan komentar lain tetap utuh.
3. Membuat `config.yaml.bak` setiap kali menyimpan.
4. Menulis lewat file sementara lalu `os.replace` (atomik — tidak ada config setengah jadi).

Sudah diuji terhadap `config.yaml` nyata: round-trip PyYAML identik, 39 section lain byte-identik, dan operasi tulis bersifat idempoten.

API key **tidak pernah** ditulis ke `config.yaml`. Key disimpan di `~/.hermes/.env` (mode `600`) dan dirujuk lewat `key_env`. Nama variabel dibuat unik per provider (hash ikut menyertakan nama provider) agar dua provider dengan host sama tidak saling menimpa.

## Struktur File

```
~/.hermes/config.yaml        # custom_providers dikelola tool ini
~/.hermes/.env               # API key (HERMES_CUSTOM_<HOST>_<HASH>_API_KEY)
~/.hermes/.hermes-tools.json # setting tool: timeout + mode per provider
~/.hermes/hermes-tools.log   # log kegagalan sync
```

## Catatan

- Restart gateway/sesi setelah mengubah provider agar perubahan terbaca penuh.
- Menghapus provider **tidak** menghapus variabel key di `.env` (sengaja, agar key tidak hilang tanpa jejak) — hapus manual bila perlu.
- `hermes config set model.default '<model>'` untuk menjadikan model sebagai default global.

## Lisensi

MIT
