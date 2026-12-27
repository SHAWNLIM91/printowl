# Contributing to printowl

An idea, a translation or a clear bug report can be as useful as a patch. English and Korean are both welcome. 한국어로 아이디어나 사용 경험만 남겨 주셔도 좋습니다.

The project started with SHAWNLIM91's P1S, design decisions and hands-on testing. OpenAI Codex assisted extensively with implementation, tests and documentation. Human contributors take responsibility for the changes they submit.

## Pick a starting point

- [Report a bug](https://github.com/SHAWNLIM91/printowl/issues/new?template=bug.yml) with the shortest steps that reproduce it.
- [Share an idea](https://github.com/SHAWNLIM91/printowl/issues/new?template=idea.yml) by describing a moment when you wanted the dashboard to do something different.
- [Report compatibility](https://github.com/SHAWNLIM91/printowl/issues/new?template=compatibility.yml) with your model, firmware version, host OS and number of printers. Separate real observations from replay and simulation.
- For sensitive issues, read [SECURITY.md](SECURITY.md) first. Never post an access code, serial number, device address, unedited photo, database or full log.

## Run it locally

Fork the repository, clone your fork and run these commands from the project root with Python 3.9 or later. On Windows, use `py -3` in place of `python3`.

```sh
git switch -c improve-camera-status
python3 -B -m unittest discover -s tests
python3 -B -m guardian serve --port 8765 --db data/contributor-demo.sqlite3
```

Open the [simulated print](http://127.0.0.1:8765/?view=print&scenario=mock-printing-normal) and then the [simulated tangle](http://127.0.0.1:8765/?scenario=mock-anomaly&auto_pause=off). Stop the demo with Ctrl+C. Some optional tests skip when their dependencies are unavailable. Loopback tests use local sockets. The demo needs no printer, account, model or access code.

## Before a pull request

1. Keep the change focused. Describe the problem, the fix and any limitations. Add a regression test when fixing a bug. For new public files, update the explicit list in [the source exporter](packaging/export_source.py).
2. Test with mock printers or replay fixtures. Never provoke a real failure. Keep hardware monitoring alert-only, preserve authentication checks and keep the microSD preflight read-only.
3. Run the tests again and report the command, results and skipped checks. Look over `git diff --cached` for private data. Use synthetic examples whenever possible.
4. Open a pull request against `main`. If AI helped, describe what you reviewed and tested. Only submit work you have permission to share under [GPL-3.0-only](LICENSE). Credit any third-party sources and retain their notices.

## 한국어로 참여하기

[이슈](https://github.com/SHAWNLIM91/printowl/issues/new/choose)에서 오류, 아이디어, 호환성 중 하나를 골라 주세요. 실제 프린터에서 본 현상과 모의·재생 결과를 구별하고, 장비 식별 정보와 원본 사진은 빼 주세요. 보안 문제는 [비공개 제보 안내](SECURITY.md)를 따르세요.

코드를 변경했다면 위 명령으로 시험한 뒤 결과와 생략한 항목을 PR에 적어 주세요. AI 도구를 썼다면 사람이 확인한 범위를 알려 주세요. 프로젝트에 기여하는 코드는 GPLv3 전용 조건으로 공유합니다.
