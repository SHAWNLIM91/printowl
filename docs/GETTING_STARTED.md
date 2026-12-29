# From the demo to your P1S

[Demo](../README.md#try-the-demo) · [Downloads](https://github.com/SHAWNLIM91/printowl/releases/latest) · [한국어 상세 안내](ALWAYS_ON.md)

## 1. Choose where to run it

![The P1S connects to a Windows PC at home. A Mac and iPhone connect privately to that PC.](../assets/portfolio/server-map.svg)

Leave one computer on the printer's network. We tested one P1S first on Windows x64 and then on Ubuntu. For Ubuntu, follow the [installation steps in the README](../README.md#ubuntu-server) and skip the Windows installer. See the [Mac guide](REMOTE_ACCESS.md) for another host option. The Windows first-install ZIP is for a new installation. Existing users should read step 4 before changing anything.

## 2. Install the Windows host

Use an idle printer, Bambu Studio and Tailscale on your own PC. Sign in to the same private network on your phone. Read the [full setup guide](ALWAYS_ON.md) before proceeding. The installer needs administrator rights, creates a startup task and configures Tailscale Serve on port 8443. Check for an existing service on that port first.

1. Download the x64 first-install ZIP and `SHA256SUMS` from the same release. Compare the SHA-256 in PowerShell with the matching line in the list.
2. Extract the entire ZIP. Run `Install-Printowl.cmd` in the extracted folder. Supply the printer's private IP, serial number and LAN access code locally when prompted. Use the trusted certificate from Bambu Studio. Keep credentials and the resulting private URL off GitHub.
3. On the host, open the [local dashboard](http://127.0.0.1:8765/?view=print). Compare progress with Bambu Studio and check that the camera updates. Use only the private HTTPS address on your phone. Keep the local dashboard and printer ports off the public internet.

```powershell
Get-FileHash .\printowl-0.5.6-windows-x64-install.zip -Algorithm SHA256
```

![Simulated dashboard and mobile view of the same print.](../assets/portfolio/printowl-overview.png)

A running dashboard alone does not confirm a live feed or phone alerts. In the Korean UI, **출력** opens the print view and **설정** opens settings.

## 3. Decide which alerts you want

The base installation can display a camera without running an AI model. The iPhone alert in the README used the optional auxiliary detector. To reproduce that configuration, follow the [Windows detector instructions](ALWAYS_ON.md#scout) and [notification setup](ALWAYS_ON.md#alerts). You need separate weights and OpenCV. Ollama provides a separate local review path.

Test delivery with a test notification. Keep personally identifying information out of notification topics. Never cause a failure on purpose. Even with alerts configured, a quiet phone cannot tell you a print is safe.

## 4. Check recording before updating

The Windows updater sets up local recording on the primary printer. Recordings have no automatic expiry. If you do not want recording, skip the updater. Back up your private configuration and history before updating an idle host. The `-after-print` ZIP waits for two new idle or finished reports from every registered printer before stopping the old service. The standard update and the waiting variant both omit model weights. If you use the detector, prepare a matching build first. See [update instructions](ALWAYS_ON.md#update).

## 5. Add another printer only after the first works

![Two simulated P1S printers with separate progress and camera views.](../assets/portfolio/multiple-printers.png)

The [multi-printer guide](ALWAYS_ON.md#multiple) describes registration. We used simulated printers for concurrent testing. If you have several P1S printers, a [brief compatibility report](https://github.com/SHAWNLIM91/printowl/issues/new?template=compatibility.yml) can help us document real limits.
