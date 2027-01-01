<p align="center">
  <img src="assets/printowl-designs/pictogram.svg" width="64" alt=""><br>
  <strong>printowl</strong>
</p>

<h1 align="center">The print failed. The owl didn't.</h1>
<p align="center"><strong>출력은 실패했다. 부엉이는 실패하지 않았다.</strong></p>

**printowl**은 집에 있는 PC로 Bambu Lab P1S의 카메라 영상을 분석합니다. 필라멘트가 엉킨 모습이 반복해서 보이면 iPhone으로 알려 줍니다.

**0.5.9** · Mac·iPhone·[Android](android/README.md)에서 다시 경고한 이유와 **사진과 자동 학습**의 대기 사유를 확인하세요.

같은 출력 구간에서 정상으로 확인한 사진을 최대 8장까지 비교합니다. 두 새 사진 모두 같은 정상 예시와 비슷할 때만 풀린 필라멘트 경고를 보류합니다. 변화가 보이거나 비교할 수 없으면 경고를 다시 열고 이유를 표시합니다. 정상 예시와 비슷하게 보이는 실제 엉킴은 놓칠 수 있으니 카메라도 확인하세요. 사진 비교에는 서버의 NumPy와 OpenCV가 필요합니다.

선택형 Ubuntu 학습은 서로 다른 정상 출력이 2건 이상이면 엉킴 사례가 부족해도 기존 공개 학습 자료로 보충할 수 있습니다. 출력 단위로 학습과 평가를 분리합니다. 운영 모델은 자동 교체하지 않습니다.

Mac 원격 화면과 iPhone·Android에서 경고 당시 사진을 보고 정상 또는 실제 엉킴으로 표시하세요. **사진과 자동 학습**에서 분류별 장수와 마지막 학습 완료 시각을 볼 수 있습니다. [Ubuntu 자정 학습](docs/LEARNING.md)은 따로 설정하며, 학습 결과는 검토용으로 저장합니다.

[Android 앱 개발판](android/README.md)에서 데모를 둘러보고 같은 서버에 연결할 수 있습니다. 잠금 화면 알림에는 기존 ntfy 또는 웹앱을 사용합니다.

[0.5.9 다운로드](https://github.com/SHAWNLIM91/printowl/releases/tag/v0.5.9) · [Ubuntu 서버 설치](#ubuntu-서버-설치) · [장비 없이 체험](#장비-없이-체험) · [Windows 설치](docs/ALWAYS_ON.md) · [여러 대 연결](docs/ALWAYS_ON.md#multiple) · [기본 구성 그림 가이드 PDF · 0.3.0](docs/printowl-server-guide.pdf) · [English](README.md) · [참여하기](CONTRIBUTING.md)

![왼쪽은 AI로 만든 민트색 부엉이 배경 위의 실제 iPhone 엉킴 알림, 오른쪽은 노란 필라멘트가 뒤엉킨 실제 P1S 카메라 사진.](assets/portfolio/printowl-p1s-2026-12-26.svg)

*개인정보 보호를 위해 iPhone 배경만 AI로 새로 만들었습니다. 알림 카드와 P1S 카메라 사진은 실제 화면에서 잘라 썼습니다.*

**2026년 12월 26일 · 실제 P1S 출력**

분명 4인치 어댑터를 뽑고 있었습니다. 그런데 iPhone에 이런 알림이 떴습니다.

> 보조 AI가 필라멘트 엉킴을 3회 연속 의심했습니다. 카메라를 확인하세요.

카메라를 열어 보니 베드 위에는 노란 스파게티가 한가득이었습니다.

출력 실패가 이렇게 반가울 줄은 몰랐습니다.

**printowl은 알림만 보냅니다.** 실제 P1S를 자동으로 일시정지하거나 출력을 취소하지 않습니다. 카메라를 확인하고 필요한 조작은 Bambu Studio나 Bambu Handy에서 직접 합니다.

## 장비 없이 체험

Python 3.9 이상과 Git이 있으면 프린터, Tailscale, 모델 없이 **모의 대시보드**를 실행할 수 있습니다. 이미 내려받았다면 `printowl` 폴더에서 마지막 줄만 실행합니다. Windows에서는 `python3` 대신 `py -3`을 사용할 수 있습니다.

```sh
git clone https://github.com/SHAWNLIM91/printowl.git
cd printowl
python3 -B -m guardian serve --port 8765 --db data/public-demo.sqlite3
```

터미널을 열어 둔 채 [정상 출력](http://127.0.0.1:8765/?view=print&scenario=mock-printing-normal) → [필라멘트 이상](http://127.0.0.1:8765/?scenario=mock-anomaly&auto_pause=off) → [microSD 오류 재생](http://127.0.0.1:8765/?view=preflight&scenario=replay-microsd-sample) 순으로 열어 보세요. **설정 → 테스트 도구**에서도 시나리오를 바꿀 수 있습니다. 종료하려면 터미널에서 Ctrl+C를 누르세요.

![합성 데이터로 구성한 Mac 원격 대시보드와 iPhone 화면. 두 화면에 동일한 출력의 진행률과 온도가 표시됩니다.](assets/portfolio/printowl-overview.png)

*이 대시보드는 합성 데이터로 구성한 Mac 원격 화면과 iPhone 시뮬레이터입니다.*

## Ubuntu 서버 설치

```text
P1S → Ubuntu 한 대 → Tailscale HTTPS 8443 → 맥북 · iPhone · Android
           └─ 로컬 대시보드 8765와 작업 이력
```

**1. 새 서버에 설치합니다.** P1S와 같은 네트워크에 Ubuntu PC를 연결하세요. Python 3.9 이상, `python3-venv`, curl과 [Tailscale](https://tailscale.com/docs/install/linux)이 필요합니다. Bambu Studio의 신뢰할 수 있는 프린터 CA 인증서를 `~/printer.cer`로 복사하세요. 서버를 운영할 일반 계정의 Bash에서 아래 명령을 실행합니다. 기존 설정이나 데이터 폴더가 있으면 설치를 중단합니다.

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

**2. 프린터와 계정 정보를 입력하고 오프라인으로 검사합니다.** 서버와 휴대폰을 같은 Tailscale 계정에 연결하세요. Ubuntu 기기의 전체 DNS 이름은 `https://`, 끝의 점, 포트를 빼고 입력합니다. LAN Access Code는 화면에 표시되지 않습니다. 설정 파일 네 개는 비공개로 보관하세요. 입력을 잘못했다면 [설정 파일](docs/UBUNTU.md)을 수정하고 다음 단계의 `ubuntu check`를 다시 실행하세요.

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

**3. 수집기 한 대만 실행합니다.** 서버를 옮긴다면 기존 이력과 설정을 백업하고 출력이 끝난 뒤 이전 수집기를 중지하세요. 이력과 알림 구독은 자동으로 옮겨지지 않습니다. 데모도 종료하고 `ss -ltn`에서 8765·8770, `tailscale serve status`에서 8443이 비어 있는지 확인하세요.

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

**4. 맥북과 휴대폰을 연결합니다.** 서비스가 `active`이고 로컬 응답의 `release`가 `0.5.9`이면 아래 명령으로 소유자 전용 중계를 연결하세요. 승인 안내가 나오면 확인합니다. 로컬 포트를 인터넷에 직접 공개하지 마세요.

```bash
tailscale serve --bg --https=8443 http://127.0.0.1:8770
```

`https://host.example.ts.net:8443`에서 기기 주소를 바꿔 [Mac](docs/REMOTE_ACCESS.md)과 [iPhone](ios/README.md) 또는 [Android](android/README.md)에 저장하세요. **상태 수신 시각과 카메라 사진이 모두 바뀌는지** 확인합니다. 로그인 전부터 실행하려면 Ubuntu 계정 소유자가 `loginctl enable-linger "$USER"`를 적용하고 다음 재부팅 후 수신을 다시 확인하세요.

녹화와 보조 AI는 기본으로 꺼져 있습니다. 보조 AI에는 모델 가중치와 같은 가상 환경의 OpenCV·NumPy가 필요합니다. [설정과 로그, 선택 기능 안내](docs/UBUNTU.md)

## 실제 프린터로 사용하기

처음에는 작업용 노트북으로 프린터를 지켜봤습니다. 노트북을 들고 나가면 감시도 같이 끝났습니다. 그래서 집에 남는 인텔 맥북에 Boot Camp로 Windows를 설치해 서버로 썼습니다. 이후 Ubuntu 미니 PC로 옮겼습니다. 실제 P1S 한 대에서 맥북으로 새 상태와 서로 다른 사진을 받았고, iPhone에서도 0.5.6과 영상 갱신을 확인했습니다. Ubuntu 출력 중 녹화와 알림 도착은 추가 검증이 필요합니다.

![집 안 P1S와 Windows 서버, 집 밖 Mac·iPhone의 연결 경로](assets/portfolio/server-map.svg)

1. [Windows 상시 서버](docs/ALWAYS_ON.md)를 P1S와 같은 집 네트워크에 둡니다. [Ubuntu](docs/UBUNTU.md) 또는 [집에 두는 Mac](docs/REMOTE_ACCESS.md)도 선택할 수 있습니다. 수집 서버는 한 대만 실행합니다.
2. [Mac 앱과 iPhone 연결](docs/ALWAYS_ON.md#clients)에서 같은 서버 주소를 저장하고 셀룰러로 검사합니다. [iPhone 앱 빌드](ios/README.md)
3. [로컬 Vision과 ntfy](docs/ALWAYS_ON.md#alerts)를 선택해서 구성합니다. 제3자 서비스의 동작과 전송 데이터는 [원격 연결 안내](docs/REMOTE_ACCESS.md)에 정리했습니다.

**사진 속 알림을 쓰려면**　Windows 주 프린터에 [보조 모델](docs/ALWAYS_ON.md#scout)을 구성하고, 알림 경로를 선택해 잠금 화면에서 수신을 확인하세요. 0.5.9 소스에는 [판독 코드](guardian/fast_vision.py)가 들어 있습니다. 모델 가중치와 OpenCV는 별도로 설치합니다.

**기존 서버를 업데이트한다면**　[업데이트 안내](docs/ALWAYS_ON.md#update)에서 녹화 폴더와 보조 모델 포함 여부를 먼저 확인하세요. Mac과 iPhone은 [빌드 안내](docs/ALWAYS_ON.md#clients)를 따르세요. 개인 서명, 장비 설정과 카메라 원본 영상은 배포하지 않습니다.

## 알림을 받으면

**카메라부터 확인하세요.** 위 사진의 보조 AI는 같은 출력 구간에서 서로 다른 세 프레임에 연속으로 엉킴 징후가 보이면 주의를 요청합니다. [보조 AI 알림](guardian/push_monitor.py)은 별도로 실행되는 로컬 Vision 모델의 판독 결과와 구분합니다.

로컬 Vision이 반복해서 이상을 감지하면 경고 당시 사진과 현재 화면을 비교할 수 있습니다. 정상 출력이라면 **정상으로 표시**를 누르세요. 해당 경고의 반복 알림이 끝나고, 다음 판독 때 같은 프린터의 정상 예시로 사진 한 장을 참고합니다. [사진 보관과 삭제](docs/ALWAYS_ON.md#review)

**알림이 없어도 실패할 수 있습니다.** [0.3.0 단일 사진 평가](docs/VISION_EVALUATION.md)에서 당시 모델은 엉킴 사진 9장을 모두 놓쳤습니다. 결함 표시가 없는 사진 17장에서 오탐은 없었습니다. 위 사례 한 건으로 실제 출력의 감지율이나 감지 속도를 판단할 수는 없습니다. printowl은 무인 출력의 안전을 보장하지 않습니다.

## 실패한 사진을 다음 출력에 활용하기

Mac과 iPhone 앱에서 **출력 → 실패사례 등록하기**를 열고 현재 화면을 저장하거나 사진을 선택하세요. **실패사례 목록**에서 등록 시각과 사진을 최신순으로 네 장씩 볼 수 있습니다.

집 서버는 같은 프린터에 등록한 사진을 중복 없이 최대 300장 보관합니다. 다음 로컬 판독에 한 장을 참고할 수 있습니다. [과거 사진을 현재 경고와 구분하는 방법과 검증 범위](docs/releases/0.5.3.md)를 확인하세요.

## 여러 대를 쓸 때

**실제 장비로는 P1S 한 대를 확인했고, 두 대 동시 수집은 모의 장비로 테스트했습니다.**

서버 한 대가 등록된 P1S의 상태와 카메라를 동시에 수집합니다. Mac에서 2호기의 필라멘트를 등록하는 동안 iPhone에서는 1호기의 진행률을 볼 수 있습니다. 한 대만 쓰면 기존 주소와 기록을 유지하고 기기 선택 메뉴는 숨깁니다.

![합성 데이터로 촬영한 Mac 원격 화면의 2호기 68%와 iPhone 시뮬레이터의 1호기 17%](assets/portfolio/multiple-printers.png)

**같은 작업 번호가 두 프린터에서 들어오면 어떻게 될까요?** 추가 프린터마다 [연결과 SQLite 저장소](guardian/fleet.py)를 분리하고 경고 ID에 기기 구분값을 넣었습니다. 한쪽에서 정상 확인을 눌러도 다른 쪽 경고는 남습니다. [설정과 등록 해제](docs/ALWAYS_ON.md#multiple) · [동시 수집 시험](tests/test_fleet.py)

## 출력 전부터 완료까지

| 시점 | 확인할 수 있는 것 |
| --- | --- |
| 출력 전 | microSD 인식과 읽기·쓰기 근거, 필라멘트 개봉·건조일, 보관함 습도와 지역 날씨를 확인합니다. |
| 출력 중 | 진행률과 레이어, 온도, 남은 시간과 필라멘트 공급원을 봅니다. 3MF의 예상 사용량이나 직접 잰 무게를 기록합니다. |
| 출력 완료 | 완료 보고를 확인하면 연결된 스풀에서 사용량을 한 번 차감합니다. 관측이 끊기거나 공급원이 바뀌면 차감을 보류합니다. |
| 정비 시점 | 부품별로 정한 주기가 오면 화면에 표시하고 설정된 ntfy로 알립니다. Mac과 iPhone에서 같은 정비 기록을 볼 수 있습니다. |

[스풀 관리와 정비 알림 사용법](docs/ALWAYS_ON.md#supplies) · [반복 보고와 동시 수정 시험](tests/test_inventory.py)

<details>
<summary><strong>어떻게 검증했나요?</strong></summary>

| 검증 방식 | 결과 |
| --- | --- |
| 실제 출력 실패 · 2026년 12월 26일 | iPhone에 보조 AI 주의 알림이 표시됐고 이후 P1S 카메라에서 엉킨 필라멘트를 확인했습니다. 감지 시작 시각과 발송 지연은 측정하지 않았습니다. |
| 여러 대 동시 수집 · 모의 | 같은 작업 ID로 17%와 68%를 동시에 전달했습니다. 카메라, 정상 확인, 정비 시간과 스풀을 분리했고 등록 해제·재등록 후 기존 이력을 확인했습니다. 실제 P1S 여러 대의 동시 부하는 측정하지 않았습니다. |
| 실제 P1S와 집 PC | 진행률 변화, 서로 다른 카메라 프레임 수신, 정상 출력의 로컬 Vision 판독을 확인했습니다. |
| 실제 iPhone과 Mac | Wi-Fi를 끈 iPhone에서 진행률과 카메라를 확인했습니다. iPhone에서 바꾼 정비 시간이 Mac에서 탭을 다시 열었을 때 일치했습니다. |
| 별도 알림 시험 | printowl을 닫고 iPhone을 잠근 상태에서 ntfy **테스트 알림**을 확인했습니다. |
| 합성 데이터와 모의 시각 | 반복 이상, 5분 간격 최대 6회 발송, 정상 확인, 중복 차단, 오래된 상태와 작업 변경을 시험했습니다. [감시 테스트](tests/test_auto_vision.py) · [알림 테스트](tests/test_ntfy_push.py) |
| 남은 검증 | 개인 P1S의 연속 영상에 대한 오탐률·미탐률과 장비 자동 일시정지는 검증하지 않았습니다. microSD 인식만으로 읽기·쓰기 성공을 판정하지 않습니다. |

반복 경고는 처음과 5·10·15·20·25분에 최대 여섯 번 발송할 수 있습니다. 30분 뒤 일시정지를 판단하는 경로는 모의 프린터에서만 시험했습니다. 같은 작업에 한 번만 요청하고, 통신 수락과 상태 변화를 따로 확인했습니다. [판단 코드](guardian/vision_pause.py) · [모의 시험](tests/test_vision_cycle.py)

</details>

<details>
<summary><strong>개발 중에 만난 문제와 해결 방법</strong></summary>

| 관찰한 현상 | 설계와 확인 방법 |
| --- | --- |
| 셀룰러에서 새 프레임을 기다릴 때 영상이 깜빡였습니다. | 다음 JPEG를 디코딩한 뒤 교체합니다. 갱신이 끊기면 지난 화면을 숨깁니다. [iPhone 구현](ios/Printowl/Monitor.swift) · [원격 화면](guardian/remote_dashboard.py) |
| Windows에서 정상 출력도 판독 시간이 60초를 넘었습니다. | 당시 Windows의 판독 제한을 180초로 조정했습니다. 재검증한 정상 출력 세 건은 약 160초, 100초, 90초가 걸렸습니다. 느린 판독은 감지 공백을 만들 수 있습니다. [로컬 모델 호출](guardian/local_vision.py) |
| 한 장의 사진에서는 출력물과 늘어진 필라멘트를 혼동할 수 있습니다. | 기존 로컬 Vision은 같은 출력에서 서로 다른 연속 두 장의 수신 간격이 120초 이내이고 둘 다 충분히 선명한 이상 소견일 때만 사건을 엽니다. 작업 변경이나 판독 실패 시 누적을 초기화합니다. [감시 로직](guardian/auto_vision.py) |
| 휴대폰과 Mac이 같은 기록을 동시에 수정할 수 있습니다. | SQLite에 변경 버전을 저장하고 오래된 편집을 거절합니다. 두 기기에서 수정과 원복을 대조했습니다. [저장소](guardian/store.py) · [원격 API](guardian/remote_read.py) |

</details>

## 개발 과정과 배포 파일

개발용 테스트는 프로젝트 폴더에서 실행합니다.

```sh
python3 -B -m unittest discover -s tests
```

| 버전 | 개발 기록 | 다운로드 |
| --- | --- | --- |
| **0.5.9** | [출력별 정상 사진 비교와 학습 대기 사유](CHANGELOG.md) | [0.5.9 배포 파일](https://github.com/SHAWNLIM91/printowl/releases/tag/v0.5.9) |
| **0.5.8** | [정상 확인 후 재검사와 Android 알림](CHANGELOG.md) | [0.5.8 배포 파일](https://github.com/SHAWNLIM91/printowl/releases/tag/v0.5.8) |
| **0.5.7** | [경고 사진 분류와 자정 학습](CHANGELOG.md) | [0.5.7 배포 파일](https://github.com/SHAWNLIM91/printowl/releases/tag/v0.5.7) |
| **0.5.6** | [Ubuntu 서버와 Android 개발판](CHANGELOG.md) | [0.5.6 배포 파일](https://github.com/SHAWNLIM91/printowl/releases/tag/v0.5.6) |
| **0.5.4** | [독립 저장소와 공개 기여](CHANGELOG.md) | [0.5.4 릴리스](https://github.com/SHAWNLIM91/printowl/releases/tag/v0.5.4) |
| **0.5.3** | [홈 화면 웹앱부터 실제 엉킴 알림과 실패 사례 목록까지](docs/releases/0.5.3.md) | [소스 설치](docs/ALWAYS_ON.md) · [당시 배포 파일](https://github.com/SHAWNLIM91/portfolio/releases/tag/printowl-v0.5.3) |
| **0.3.0** | [필라멘트 잔량 자동 차감과 정비 알림, 실사진 26장 검증](docs/releases/0.3.0.md) | [0.3.0 릴리스](https://github.com/SHAWNLIM91/portfolio/releases/tag/printowl-v0.3.0) |
| **0.2.2** | [AI Agent 개별 프로젝트 제출문 · 문제 정의부터 구현과 검증까지](docs/releases/0.2.2.md) | [0.2.2 릴리스](https://github.com/SHAWNLIM91/portfolio/releases/tag/printowl-v0.2.2) |

[첫 공개부터 버전별 변경 이력 보기](CHANGELOG.md) · [독립 저장소 릴리스](https://github.com/SHAWNLIM91/printowl/releases)

## 같이 만들어요

어떤 상황에서 알림이 필요했나요? [아이디어](https://github.com/SHAWNLIM91/printowl/issues/new?template=idea.yml)만 적어 주셔도 됩니다. 특히 여러 대를 쓰는 분이 실제로 확인한 상태·카메라·알림 결과가 궁금합니다. 개인 정보와 원본 영상은 빼 주세요.

SHAWNLIM91이 아이디어, 설계 방향과 P1S 실기 검증을 맡고 OpenAI Codex를 구현, 시험과 문서 작성에 활용했습니다. Bambu Lab과 독립적으로 운영하는 프로젝트입니다.

[기여 방법](CONTRIBUTING.md) · [보안 제보](SECURITY.md) · [GPL-3.0-only](LICENSE) · [외부 구성요소와 사진 출처](THIRD_PARTY.md)
