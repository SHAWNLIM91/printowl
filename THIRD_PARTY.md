# Software, models and images

[printowl](https://github.com/SHAWNLIM91/printowl) is an independent project. The [GPLv3 license](LICENSE) applies to our own software and documentation. It grants no rights to third-party branding. The upstream terms for external components still apply.

| Component | Where it is used | Source and notices |
| --- | --- | --- |
| Gradle Wrapper 8.13 | Android build only | [License](android/gradle/LICENSE) and [notice](android/gradle/NOTICE). |
| CPython | The Windows x64 first-install ZIP includes the official embeddable interpreter. The installer adjusts its module search path. | [Python distribution](https://www.python.org/downloads/release/python-3149/) and `runtime/LICENSE.txt` in the ZIP. |
| Ollama and Qwen | Optional local frame review, installed by the operator. | [Ollama](https://github.com/ollama/ollama), [Qwen model details](https://ollama.com/library/qwen3.5:9b-q4_K_M). |
| Obico and OpenCV | The auxiliary detector uses separately obtained ONNX weights and OpenCV. | [Obico model release](https://github.com/TheSpaghettiDetective/obico-server/releases/tag/ml-models-2026-11-23), [OpenCV](https://github.com/opencv/opencv), [selected packages](packaging/windows/fast-requirements.txt). |
| HTTPX, cryptography and BLE dependencies | Optional notifications and Windows sensor support. | [Push packages](packaging/windows/push-requirements.txt) and [BLE packages](packaging/windows/ble-requirements.txt). |
| SKZ and Alex Ultra | Earlier still-image evaluation. The repository contains results and references only. | [Method and dataset credits](docs/VISION_EVALUATION.md). |

The source distribution and standard Windows update omit model weights. Check the upstream terms before redistributing a custom bundle containing optional dependencies, weights or images. Keep their license notices. Bambu Studio's certificate is supplied locally by the user.

The December 2026 case study uses the maintainer's own P1S camera crop and notification. The lock-screen background was generated with AI for privacy. Other dashboard examples are marked as simulations. Please keep personal footage, device identifiers and credentials out of contributions.
