<p align="center">
  <img src="../assets/printowl-designs/pictogram.svg" width="64" alt=""><br>
  <strong>printowl</strong>
</p>

<h1 align="center">The print failed. The owl didn't.</h1>

**A local monitor for the Bambu Lab P1S.** Check the camera, get a phone alert when filament looks tangled, and keep print history on a computer you own. You decide when to stop a print.

[한국어](../README.ko.md) · [Try the demo](#try-the-demo) · [Connect a P1S](../docs/GETTING_STARTED.md) · [Downloads](https://github.com/SHAWNLIM91/printowl/releases/latest) · [Contribute](../CONTRIBUTING.md) · [GPLv3](../LICENSE)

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
| Status and camera | Tested with one P1S and a Windows host. Use a private connection for the Mac and iPhone clients. |
| Tangle alerts | The photo above shows one real incident. Reproducing this alert requires the optional Windows detector, separate Obico weights, OpenCV and a configured notification route. |
| History | Save failure examples per printer, track spools, and review maintenance. A stored photo can help the local model compare frames. |
| Several printers | Two simulated printers with the same job ID kept separate records. Real multi-printer throughput is still unknown. |

**Real printers stay alert-only.** No automatic pause or cancellation. Check the camera and printer yourself. In an [earlier evaluation](../docs/VISION_EVALUATION.md) a different, single-frame setup missed all nine labeled tangles. We have no field accuracy estimate for the auxiliary detector.

## Set up a host

Start with the [English setup guide](../docs/GETTING_STARTED.md). The detailed [Windows instructions](../docs/ALWAYS_ON.md), [Ubuntu notes](../docs/UBUNTU.md), [Mac remote guide](../docs/REMOTE_ACCESS.md) and [iPhone build guide](../ios/README.md) are in Korean.

**Before updating Windows**, read about [recording and optional components](../docs/ALWAYS_ON.md#update). The updater configures local recording for the primary printer. A standard update does not carry over custom model weights. External notification providers can receive alert data.

## Help us test a second P1S

Do both cameras keep updating when two printers start at once? A [compatibility report](https://github.com/SHAWNLIM91/printowl/issues/new?template=compatibility.yml) with host OS, printer count and what you saw would help. Leave out network details, serial numbers and footage.

[Share an idea](https://github.com/SHAWNLIM91/printowl/issues/new?template=idea.yml) · [Report a bug](https://github.com/SHAWNLIM91/printowl/issues/new?template=bug.yml) · [Security](../SECURITY.md) · [Changelog](../CHANGELOG.md)

SHAWNLIM91 designed the project and tested the physical P1S. OpenAI Codex helped implement the software, write tests and prepare documentation. Independent project, unaffiliated with Bambu Lab.

Copyright © 2026 SHAWNLIM91 and printowl contributors. Distributed under [GNU GPL version 3 only](../LICENSE), without warranty. [External components and credits](../THIRD_PARTY.md).
