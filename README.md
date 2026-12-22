# OKULIX

**A free Linux system for smart boards in Turkish schools.**
*Türk okullarındaki akıllı tahtalar için ücretsiz Linux sistemi.*

Current release: **1.0 “Clair de lune”** · Debian 13 (trixie) · KDE Plasma 6

![Desktop](docs/screenshots/desktop.png)

## Features

- **Kilit** — the board stays locked between lessons. Teachers unlock it by scanning a QR code with the OKULIX Öğretmen app, or with a 6-digit PIN. Everything runs on the local network; no cloud account, no teacher data leaves the school.
- **Akıllı Tahta** — opens see-through over whatever is on the screen so you can write on a PDF, video or web page; one button turns it into a whiteboard (blank, lined, grid, chalkboard). Pages, shapes, text, images, PDF export, automatic saving.
- **Telefondan Gönder** — send photos and files from a phone to the board over the local network, by scanning a QR code.
- **İnternetsiz Vikipedi** — Turkish Wikipedia that works without internet.
- **OKULIX Kur** — a simple installer: erase the disk, or install next to Windows.
- Touch-first desktop, Turkish everywhere, fast shutdown, 30-second power-button countdown, Windows programs through Wine.

![Tahta](docs/screenshots/tahta.png)

## Repository layout

| Folder | What is in it |
|---|---|
| `distro/` | [live-build](https://live-team.pages.debian.net/live-manual/) configuration for the ISO: package lists, build hooks and every OKULIX program (`distro/includes.chroot/usr/lib/okulix/`) |
| `android/` | **OKULIX Öğretmen**, the Flutter app for teachers |
| `docs/` | Screenshots |

## Building the ISO

On Debian 13 (trixie), as root:

```sh
apt install live-build
cp -a distro build && cd build
lb config && lb build
```

The result is `live-image-amd64.hybrid.iso`. Write it to a USB stick with `dd` or any image writer.

## Building the app

See [`android/README.md`](android/README.md).

## Türkçe

OKULIX, okullardaki akıllı tahtalar için hazırlanmış, Debian tabanlı ücretsiz bir işletim sistemidir. Öğretmenler tahtayı telefonla QR okutarak ya da PIN ile açar; Akıllı Tahta ile ekranın üstüne yazabilir, tek tuşla beyaz tahtaya geçebilir; Telefondan Gönder ile telefondaki dosyaları tahtaya aktarabilir. Her şey okulun kendi ağında çalışır, öğretmen bilgileri dışarı çıkmaz.

## Use of AI

OKULIX was built with the help of an AI coding assistant (Anthropic's Claude). Much of the code was written with it; the ideas, design decisions, testing on real hardware and the project itself are by Rüzgar Cengiz. Contributions written with AI help are welcome, but please say so in the commit message.

*OKULIX, bir yapay zeka kodlama asistanı (Anthropic Claude) yardımıyla geliştirildi. Kodun önemli bir kısmı onunla yazıldı; fikirler, tasarım kararları, gerçek donanımda testler ve projenin yönetimi Rüzgar Cengiz'e aittir.*

## License

OKULIX is free software, released under the **GNU General Public License v3.0 or later**. See [LICENSE](LICENSE).

Some files are adapted from KDE Plasma and keep their original license (GPL-2.0-or-later), noted at the top of each file.

The name “OKULIX” and the OKULIX logo are not covered by the license. Please use a different name and logo for modified versions.

Copyright © 2026 Rüzgar Cengiz
