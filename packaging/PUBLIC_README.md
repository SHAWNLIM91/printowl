<p align="center">
  <img src="../assets/printowl-designs/pictogram.svg" width="64" alt=""><br>
  <strong>printowl</strong>
</p>

<h1 align="center">The print failed. The owl didn't.</h1>

**A local monitor for the Bambu Lab P1S.** Check the camera, get a phone alert when filament looks tangled, and keep print history on a computer you own. You decide when to stop a print.

**New in 0.5.9** · See why a tangle warning returned on Mac, [iPhone](../ios/README.md) and [Android](../android/README.md). Check the learning panel to see what the midnight worker is waiting for.

After a normal review, printowl compares new suspected tangles with up to eight reviewed photos from the same print segment. Both new frames must resemble the same example to defer a warning. A scene change or unavailable comparison leaves alerts active. A real tangle that looks like an earlier photo could be missed. Check the camera. Comparison requires NumPy and OpenCV on the server.

Review the frame that triggered an alert on Mac, [iPhone](../ios/README.md) or [Android](../android/README.md). Mark it normal or confirm a tangle. Each printer shows its photo counts and the last completed training run.

The optional [Ubuntu training worker](../docs/LEARNING.md) checks for new reviews at midnight. With two separate normal prints, it can supplement missing personal tangle examples from the existing public training set. Candidates stay local for review. The live detector stays in place.

[한국어](../README.ko.md) · [Try the demo](#try-the-demo) · [Connect a P1S](../docs/GETTING_STARTED.md) · [Download 0.5.9](https://github.com/SHAWNLIM91/printowl/releases/tag/v0.5.9) · [Contribute](../CONTRIBUTING.md) · [GPLv3](../LICENSE)

![A real iPhone alert after three suspected tangles next to the P1S camera view of loose yellow filament.](../assets/portfolio/printowl-p1s-2026-12-26.svg)

I asked my P1S to print a four-inch adapter. It made yellow spaghetti. On December 26, my phone told me the detector had seen a possible tangle three times in a row. I opened the camera and took the screenshot on the right. I have never been so happy to see a failed print.

*The notification and camera crop are real. I replaced my lock-screen wallpaper with an AI-generated owl for privacy. [Read the case notes in Korean](../docs/releases/0.5.3.md).*

## Try the demo

Use Python 3.9+ and Git. The local demo runs with the standard library, simulated printers and sample events. No account, model or hardware is required. On Windows use `py -3` instead of `python3`.

```sh
git clone https://github.com/SHAWNLIM91/printowl.git
cd printowl
python3 -B -m guardian serve --port 8765 --db data/public-demo.sqlite3
```

With the terminal open, compare a [normal print](http://127.0.0.1:8765/?view=print&scenario=mock-printing-normal) with a [simulated tangle](http://127.0.0.1:8765/?scenario=mock-anomaly&auto_pause=off). Try the [microSD replay](http://127.0.0.1:8765/?view=preflight&scenario=replay-microsd-sample). Press Ctrl+C to quit. The dashboard and native clients currently use Korean.

![Simulated dashboard on a Mac and iPhone showing the same print.](../assets/portfolio/printowl-overview.png)

## What works today

| Feature | Evidence and limits |
| --- | --- |
| Status and camera | One real P1S was tested on Windows and later on Ubuntu. A Mac received fresh status and distinct JPEGs over HTTPS. The owner also confirmed live images on iPhone. Android lock-screen delivery still needs field verification. |
| Tangle alerts | The photo above shows one real incident. The original Windows setup used separate Obico weights, OpenCV and phone notifications. Alert delivery and recording during an Ubuntu print still need field testing. |
| History | Save failure examples per printer, track spools, and review maintenance. A stored photo can help the local model compare frames. |
| Several printers | Two simulated printers with the same job ID kept separate records. Real multi-printer throughput is still unknown. |

**Real printers stay alert-only.** No automatic pause or cancellation. Check the camera and printer yourself. In an [earlier evaluation](../docs/VISION_EVALUATION.md) a different, single-frame setup missed all nine labeled tangles. We have no field accuracy estimate for the auxiliary detector.

## Ubuntu server

```text
P1S → Ubuntu (one collector) → Tailscale HTTPS :8443 → Mac, iPhone or Android
             └─ local dashboard :8765 and history
```

**1. Install on a new host.** Use Bash as the account that will run printowl. You need Python 3.9+, `python3-venv`, curl and [Tailscale](https://tailscale.com/docs/install/linux). Keep Ubuntu on the same LAN as the P1S. Copy the trusted Bambu Studio printer CA file to `~/printer.cer`. These commands use the [0.5.9 release](https://github.com/SHAWNLIM91/printowl/releases/tag/v0.5.9) and stop if a printowl configuration or data folder exists.

```bash
(
  set -eu
  umask 077
  cfg="$HOME/.config/printowl"
  app="$HOME/.local/share/printowl"
  test ! -e "$cfg" && test ! -e "$app" || { echo "Existing printowl installation"; exit 1; }
  test -f "$HOME/printer.cer" || { echo "Missing ~/printer.cer"; exit 1; }
  base=https://github.com/SHAWNLIM91/printowl/releases/download/v0.5.9
  tmp=$(mktemp -d)
  cd "$tmp"
  curl -fLO "$base/printowl-0.5.9-ubuntu.tar.gz"
  curl -fLO "$base/SHA256SUMS"
  grep '  printowl-0.5.9-ubuntu\.tar\.gz$' SHA256SUMS | sha256sum -c -
  tar -xzf printowl-0.5.9-ubuntu.tar.gz
  cd printowl-0.5.9-ubuntu
  sha256sum -c SHA256SUMS
  install -d -m 700 "$cfg" "$app"
  python3 -m venv "$app/venv"
  "$app/venv/bin/python" -m pip install --no-index --no-deps ./printowl-0.5.9-py3-none-any.whl
  install -m 600 "$HOME/printer.cer" "$cfg/printer.cer"
  install -m 600 packaging/linux/printowl.service "$app/printowl.service"
)
```

**2. Set up the printer and run the offline check.** Sign in to Tailscale on the server and clients with the same account. Use the Ubuntu machine’s full DNS name without `https://`, a trailing dot or a port. The access code stays hidden. Keep all four configuration files private. To correct an entry, edit the relevant file and rerun `ubuntu check` as shown in the next step.

```bash
(
  set -euC
  umask 077
  cd "$HOME/.config/printowl"
  read -r -p 'P1S LAN IP: ' ip </dev/tty
  read -r -p 'P1S serial: ' serial </dev/tty
  read -r -p 'Tailscale login (user@example.com): ' owner </dev/tty
  read -r -p 'Ubuntu DNS (host.example.ts.net): ' dns </dev/tty
  read -rs -p 'P1S LAN Access Code: ' code </dev/tty
  printf '\n'
  test -n "$ip" && test -n "$serial" && test -n "$owner" && test -n "$dns" && test -n "$code" || exit 1
  printf 'PRINTOWL_P1S_HOST=%s\nPRINTOWL_P1S_SERIAL=%s\n' "$ip" "$serial" > printer.env
  printf '{"owner":"%s","hostname":"%s:8443","port":8770}\n' "$owner" "$dns" > remote.json
  printf '%s\n' "$code" > access-code
  "$HOME/.local/share/printowl/venv/bin/printowl" ubuntu check
)
```

**3. Start one collector.** If switching hosts, back up your settings and history, wait for the print to finish and stop the previous collector. History and subscriptions do not migrate automatically. Check `ss -ltn` for ports 8765 and 8770 and `tailscale serve status` for 8443. Continue only if the ports are free. Stop the local demo first.

```bash
(
  set -eu
  app="$HOME/.local/share/printowl"
  "$app/venv/bin/printowl" ubuntu check
  mkdir -p "$HOME/.config/systemd/user"
  test ! -e "$HOME/.config/systemd/user/printowl.service" || exit 1
  install -m 644 "$app/printowl.service" "$HOME/.config/systemd/user/printowl.service"
  systemctl --user daemon-reload
  systemctl --user enable --now printowl.service
  systemctl --user is-active printowl.service
  curl -fsS --retry 5 --retry-connrefused http://127.0.0.1:8765/healthz
)
```

**4. Connect privately.** Once the service is active and the local health check shows release `0.5.9`, share only the owner relay through Tailscale Serve. Follow any approval prompt. Keep both local ports off the public internet.

```bash
tailscale serve --bg --https=8443 http://127.0.0.1:8770
```

Save `https://host.example.ts.net:8443` with your own DNS name in the [Mac](../docs/REMOTE_ACCESS.md), [iPhone](../ios/README.md) or [Android](../android/README.md) client. Check that **both** the status time and camera image advance. For startup before login, the Ubuntu account owner can enable `loginctl enable-linger "$USER"` and verify the feed after a planned reboot.

Recording and the auxiliary detector are optional and off by default. The detector requires separate weights, OpenCV and NumPy in the service environment. [Configuration, logs and optional features in Korean](../docs/UBUNTU.md).

## Other setup guides

Start with the [English setup guide](../docs/GETTING_STARTED.md). The detailed [Windows instructions](../docs/ALWAYS_ON.md), [Ubuntu notes](../docs/UBUNTU.md), [Mac remote guide](../docs/REMOTE_ACCESS.md) and [iPhone build guide](../ios/README.md) are in Korean.

**Before updating Windows**, read about [recording and optional components](../docs/ALWAYS_ON.md#update). The updater configures local recording for the primary printer. A standard update does not carry over custom model weights. External notification providers can receive alert data.

## Help us test a second P1S

Do both cameras keep updating when two printers start at once? A [compatibility report](https://github.com/SHAWNLIM91/printowl/issues/new?template=compatibility.yml) with host OS, printer count and what you saw would help. Leave out network details, serial numbers and footage.

[Share an idea](https://github.com/SHAWNLIM91/printowl/issues/new?template=idea.yml) · [Report a bug](https://github.com/SHAWNLIM91/printowl/issues/new?template=bug.yml) · [Security](../SECURITY.md) · [Changelog](../CHANGELOG.md)

SHAWNLIM91 designed the project and tested the physical P1S. OpenAI Codex helped implement the software, write tests and prepare documentation. Independent project, unaffiliated with Bambu Lab.

Copyright © 2026 SHAWNLIM91 and printowl contributors. Distributed under [GNU GPL version 3 only](../LICENSE), without warranty. [External components and credits](../THIRD_PARTY.md).
