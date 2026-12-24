# OKULIX

**A free, open-source operating system for classroom smart boards — in Turkish and English.**
*Okullardaki akıllı tahtalar için ücretsiz, açık kaynak işletim sistemi.*

Current release: **1.0 “Clair de lune”** · Debian 13 (trixie) · KDE Plasma 6

![Desktop](docs/screenshots/desktop.png)

## Features

- **Lock** — the board stays locked between lessons. Teachers unlock it by scanning a QR code with the OKULIX Teacher app, or with a 6-digit PIN. Everything runs on the local network; no cloud account, no teacher data leaves the school.
- **Smart Board** — opens see-through over whatever is on the screen so you can write on a PDF, video or web page; one button turns it into a whiteboard (blank, lined, grid, chalkboard). Pages, shapes, text, images, PDF export, automatic saving.
- **Send from Phone** — send photos and files from a phone to the board over the local network, by scanning a QR code.
- **Offline Wikipedia** — download Wikipedia once (Turkish or English), then use it without internet.
- **Installer** — a simple installer: erase the disk, or install next to Windows.
- **Turkish and English** — choose “OKULIX - English” in the boot menu or the English button in the installer; the whole system follows: apps, lock screen, teacher web page and school panel.
- Touch-first desktop, fast shutdown, 30-second power-button countdown, Windows programs through Wine.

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

## Support OKULIX

OKULIX is free and open source and always will be. If it helps your school, you can support its development through [GitHub Sponsors](https://github.com/sponsors/nova-systems123). 💖

*OKULIX ücretsizdir ve hep öyle kalacak. Okulunuza faydalı olduysa geliştirilmesine GitHub Sponsors üzerinden destek olabilirsiniz.*

## License

OKULIX is free software, released under the **GNU General Public License v3.0 or later**. See [LICENSE](LICENSE).

Some files are adapted from KDE Plasma and keep their original license (GPL-2.0-or-later), noted at the top of each file.

The name “OKULIX” and the OKULIX logo are not covered by the license. Please uses a different name and logo for modified versions.

Copyright © 2026 Rüzgar Cengiz
