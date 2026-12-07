# Hermes Tools by NETMEDIA

Unofficial helper CLI untuk mengelola **Custom Provider (CPS)** dan **file aturan proyek** (`AGENTS.md` / `.hermes.md`) pada [Hermes Agent](https://github.com/NousResearch/hermes-agent).

Versi Hermes dari [OpenCode-Tools](https://github.com/mrhan55/OpenCode-Tools) — fitur sama, tapi menyesuaikan skema Hermes yang berbeda:

| | OpenCode | Hermes |
|---|---|---|
| Config | `~/.config/opencode/opencode.json` (`provider` / `providers`) | `~/.hermes/config.yaml` (`custom_providers`) |
| Secret | inline `options.apiKey` | `~/.hermes/.env` via `key_env` |
| Aturan | `AGENTS.md` | `AGENTS.md`, `.hermes.md`, atau global `~/.hermes/AGENTS.md` |
| Model | dict `models` | dict `models` + `model` default per provider |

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

## Fitur Utama (v1.0.1)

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

### Update Mandiri

- **[U] Cek & pasang update:** memeriksa versi terbaru di repo. Bila ada, ditampilkan pilihan **Update sekarang** atau **Nanti saja**.
- **Notifikasi otomatis:** banner menampilkan `Update : versi X.Y.Z tersedia!` begitu versi baru terdeteksi — tidak perlu membuka GitHub.
- **CLI:** `hermes-tools --check-update` untuk cek saja (exit code `1` bila ada update) dan `hermes-tools --update` untuk memasang langsung.

### Rules Setting

- **[9] Pasang file aturan (pengguna baru):** membuat template di global (`~/.hermes/AGENTS.md`), folder saat ini, `.hermes.md`, atau custom path.
- **[E] Edit file aturan (auto-cek editor):** mencari file aturan yang ada (termasuk custom path), memilih editor (`$EDITOR` → `nano` → `vim` → `vi`), dan memasang `nano` otomatis sesuai OS bila belum ada.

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
