# Optional Ubuntu training worker

The standard server stores reviewed frames and displays counts. The worker is an opt-in experiment for a single local collector. It compares model candidates offline. A completed run does not replace the live detector or change printer settings.

## 1. Review the alert frame

```mermaid
flowchart LR
    A[Alert frame] --> B[Normal]
    A --> C[Confirmed tangle]
    A --> D[Unsure]
    B --> E[Close this alert]
    C --> F[Keep monitoring and alerts]
    D --> G[Leave unlabelled]
```

Use the photo on the warning card. The current video may already show a different scene. In the Mac remote dashboard, iPhone or Android app, choose **정상으로 표시** for normal or **실제 엉킴** for tangled filament and confirm. A later alert can still open for the same print. These buttons do not pause the printer.

**사진과 자동 학습** shows per-printer counts for normal, tangle and general failure photos, plus the last successful run. General failures, unverified legacy images and conflicting labels are excluded from training. Photo counts can exceed eligible job counts.

## 2. Prepare the experiment separately

```mermaid
flowchart LR
    A[Pinned public data and model] --> B[Local feature cache]
    B --> C[Baseline adapter]
    C --> D[Offline verification]
```

Start with a working [Ubuntu server](UBUNTU.md) on the same account, using loopback port 8765. Use a private copy of the full release source in an empty directory at `~/.local/opt/printowl-learning`. Keep the existing collector in its own directory. The wheel and Ubuntu server archive omit training dependencies, model weights and photos.

Use Python 3.12. Review the upstream dataset and model terms and the URLs in [prepare.py](../evals/vision/tangle/prepare.py) before downloading. Installing packages and fetching the pinned public inputs require network access. Initial encoding and training can take much more memory and time than the scheduled worker. Use a separate machine for preparation if necessary. Copy only the verified public cache to the same relative path and recreate the virtual environment locally.

```bash
(
  set -eu
  umask 077
  cd "$HOME/.local/opt/printowl-learning"
  test ! -e ready
  test ! -e venv
  python3.12 -m venv venv
  p=venv/bin/python
  v=evals/vision/tangle
  export PRINTOWL_EVAL_DIR=build/vision-1228 HF_HUB_OFFLINE=1
  "$p" -m pip install -r "$v/requirements.txt"
  "$p" -B "$v/prepare.py" --download
  "$p" -B "$v/encode.py"
  "$p" -B "$v/tune.py" --train
  "$p" -B "$v/check.py"
  "$p" -B "$v/prepare.py"
  touch ready
)
```

## 3. Enable the timer only after verification

```mermaid
flowchart LR
    A[Server midnight] --> B{New eligible jobs?}
    B -->|Yes| C{Idle and enough resources?}
    B -->|No| D[Wait until next midnight]
    C -->|Yes| E[Compare candidates]
    C -->|No| D
    E --> F[Save private report]
```

For a first installation, run these commands under the collector's user account. Check the server time zone. Its user service manager must be running at 00:00. Missed runs wait for the next midnight.

```bash
(
  set -eu
  cd "$HOME/.local/opt/printowl-learning"
  test -f ready
  unit="$HOME/.config/systemd/user"
  mkdir -p "$unit"
  for ext in service timer; do
    file="printowl-learning.$ext"
    test ! -e "$unit/$file" && test ! -L "$unit/$file" || exit 1
  done
  install -m 600 packaging/linux/printowl-learning.{service,timer} "$unit/"
  systemctl --user daemon-reload
  systemctl --user enable --now printowl-learning.timer
  systemctl --user list-timers printowl-learning.timer
)
```

From 0.5.9, the Ubuntu worker needs two or more reviewed normal print jobs, with separate jobs for training and evaluation. When either split lacks a confirmed tangle, the worker adds up to 13 distinct positive groups from the cached public training split to the training batch. It excludes all evaluation groups. Public validation and test results remain separate. A personal holdout with no tangles cannot estimate tangle recall. Check `private_holdout_has_tangles` and `public_positive_replay` in each private report.

Update the worker files alongside the server while the worker is inactive. Keep the same private data directory. The standalone periodic command keeps its two-class requirement. The server reports the most recent check or the missing normal prints under **사진과 자동 학습**. Reviewed frames stay on the collector.

The printer must report a fresh idle or finished state. Start requires 4 GiB each of available memory and disk space. The service limits memory to 3 GiB. Printing, a lost connection or insufficient resources interrupts training. A temperature update alone cannot establish job state. The standard collector waits for printer reports. The optional fixed full-status request is disabled in a standard installation.

## 4. Inspect results or turn off training

```mermaid
flowchart LR
    A[Timer check] --> B[User journal]
    C[Completed comparison] --> D[Private report and app timestamp]
```

Read `journalctl --user -u printowl-learning.service -n 20 --no-pager`. Look for `waiting`, `unchanged`, `deferred` or `trained`. Keep `build/vision-periodic/` private. Each printer has a `latest.json` and per-run reports. Review false positives and missed tangles before drawing conclusions. Deleting a photo does not erase older reports or backups.

To stop the schedule and any running candidate comparison while keeping the collector active, use the following commands.

```bash
systemctl --user disable --now printowl-learning.timer
systemctl --user stop printowl-learning.service
```

## Optional offline comparison in 0.5.8

With the local model, public features and a validated two-class review manifest in place, run `python evals/vision/tangle/feedback.py MANIFEST build/margin-run --margin` from the project root. Use a new private output directory. This extra experiment freezes the classification head for 24 epochs. It adds a penalty for losing evidence on public positive frames. It runs separately from the midnight worker and keeps the original threshold.

In a local experiment, 13 normal frames from one print were balanced against 13 public positive training jobs. The starting adapter flagged all 13 normal frames. The candidate flagged none of those **training** frames. It classified two separate personal examples correctly. We reused the evaluation sets across experiments, so these results cannot establish accuracy on new prints. No personal images, adapters or live detector changes are included.
