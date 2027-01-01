# Ubuntu에서 printowl 서버 실행

0.5.9에서는 Ubuntu 한 대가 P1S 한 대의 상태와 카메라를 수집합니다. 실제 P1S에서 맥의 HTTPS 조회와 iPhone의 카메라 갱신을 확인했습니다. 실제 출력 중 녹화와 알림 도착, 재부팅 뒤 재연결은 추가 확인이 필요합니다.

새 서버는 [한국어 README의 배포 파일 설치](https://github.com/SHAWNLIM91/printowl/blob/v0.5.9/README.ko.md#ubuntu-서버-설치) 또는 아래 방법 중 하나를 선택하세요. 두 방법을 겹쳐 실행하지 마세요.

```text
 P1S ── 상태·카메라 ──▶ Ubuntu의 printowl ──▶ 로컬 작업 기록
                         │
                         ├─ 127.0.0.1:8765   로컬 관리
                         └─ 127.0.0.1:8770   소유자 전용 중계
                                     │
                           Tailscale HTTPS :8443
                             ┌───────┴───────┐
                          맥북 원격 창     iPhone 앱
```

Windows 서버가 수집 중이면 Ubuntu에서 **오프라인 설정 검사까지만** 진행하세요. 서버 변경 시 기존 작업 이력, 저장 사진, 푸시 설정과 앱 주소는 자동으로 이전되지 않습니다.

집에 있는 Ubuntu PC가 P1S의 상태 포트 `8883`과 카메라 포트 `6000`에 연결할 수 있어야 합니다. Ubuntu PC의 터미널에서 `python3 --version`으로 Python 3.9 이상인지 확인하세요. 설치와 설정은 printowl을 계속 실행할 Ubuntu 사용자로 진행합니다.

## 소스에서 설치

이 안내는 Ubuntu 한 대에서 수집할 때 사용합니다. [집 서버와 클라이언트의 역할](ALWAYS_ON.md)을 먼저 확인하세요. 저장소를 내려받은 뒤 `printowl` 폴더에서 실행하세요.

```bash
install -d -m 700 "$HOME/.local/share/printowl" "$HOME/.config/printowl"
python3 -m venv "$HOME/.local/share/printowl/venv"
"$HOME/.local/share/printowl/venv/bin/python" -m pip install --no-deps .
"$HOME/.local/share/printowl/venv/bin/printowl" --version
```

`venv`가 없어 가상 환경을 만들 수 없으면 Ubuntu 관리자가 `sudo apt install python3-venv`로 설치한 뒤 가상 환경 만들기부터 다시 실행합니다.

## 프린터와 원격 접속 설정

1. `~/.config/printowl/printer.env`에 아래 두 줄을 저장합니다. 각 값을 직접 접속할 P1S의 사설 IP와 일련번호로 바꿉니다.

   ```dotenv
   PRINTOWL_P1S_HOST=192.0.2.10
   PRINTOWL_P1S_SERIAL=YOUR_P1S_SERIAL
   ```

2. 신뢰할 수 있는 Bambu Studio 설치본의 공개 인증서 `printer.cer`를 `~/.config/printowl/printer.cer`로 복사합니다. 이 파일은 P1S와 통신할 때 TLS 인증서를 확인하는 데 사용합니다.
3. Ubuntu 터미널에서 다음 명령을 실행하고 안내가 나오면 해당 P1S의 LAN Access Code를 입력합니다. 코드가 터미널에 표시되지 않으며, 서비스는 같은 사용자만 읽을 수 있는 파일에서 코드를 읽습니다.

   ```bash
   (
     umask 077
     read -r -s -p 'P1S LAN Access Code: ' printowl_code
     printf '\n'
     if [ -n "$printowl_code" ]; then
       printf '%s\n' "$printowl_code" > "$HOME/.config/printowl/access-code"
     fi
   )
   ```

4. PC와 iPhone의 Tailscale을 같은 계정에 연결하고, Ubuntu 기기의 Tailscale DNS 이름을 확인합니다. `~/.config/printowl/remote.json`에 아래 형식을 저장합니다. `owner`에는 Tailscale 로그인 이름을, `hostname`에는 Ubuntu 기기의 전체 DNS 이름과 `:8443`을 입력합니다. `port`는 printowl의 루프백 포트입니다. [Ubuntu용 Tailscale](https://tailscale.com/docs/install/linux)

   ```json
   {
     "owner": "owner@example.com",
     "hostname": "home-pc.example-tailnet.ts.net:8443",
     "port": 8770
   }
   ```

   ```bash
   chmod 600 "$HOME/.config/printowl/"{printer.env,printer.cer,access-code,remote.json}
   ```

설정 파일과 작업 이력은 사용자 폴더에 보관합니다. 공개 소스나 릴리스에 포함하는 것은 wheel, 서비스 템플릿과 이 문서입니다.

## 오프라인 설정 검사

`printer.env`는 위의 두 항목만 따옴표 없이 한 줄씩 입력합니다. 설정과 데이터 폴더는 소유자 전용이어야 합니다. 아래 명령은 파일 권한과 형식, CA 로딩, 원격 주소와 선택 기능의 입력을 검사합니다. 프린터와 네트워크에 접속하거나 데이터베이스를 만들지 않습니다.

```bash
"$HOME/.local/share/printowl/venv/bin/printowl" ubuntu check
```

## 서비스 실행과 P1S 확인

아래는 실제 전환 시점의 절차입니다. 기존 수집기가 같은 프린터를 감시하는 중에는 새 서비스를 시작하지 마세요. 원격 중계 포트가 사용 중이면 Ubuntu 서비스는 장비 수집을 시작하지 않습니다.

Ubuntu의 `8765`, `8770` 포트에 이미 실행 중인 서비스가 있는지 확인합니다. 두 포트를 이 구성에 사용할 수 있으면 소스의 `printowl` 폴더에서 사용자 서비스를 설치합니다. [systemd 서비스 매뉴얼](https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html)

```bash
ss -ltn '( sport = :8765 or sport = :8770 )'
mkdir -p "$HOME/.config/systemd/user"
install -m 644 packaging/linux/printowl.service "$HOME/.config/systemd/user/printowl.service"
systemctl --user daemon-reload
systemctl --user enable --now printowl.service
systemctl --user status printowl.service
```

Ubuntu에서 [출력 화면](http://127.0.0.1:8765/?view=print&scenario=lan)을 엽니다. 정상 출력 중인 작업의 진행률 또는 레이어가 갱신되고 서로 다른 카메라 프레임 두 장 이상이 들어오는지 확인합니다. 브라우저가 없으면 Ubuntu 터미널에서 아래 명령을 몇 초 간격으로 반복해 새 상태 수신 시각과 프레임 수가 갱신되는지 확인합니다.

```bash
curl -fsS http://127.0.0.1:8765/api/live-link |
  python3 -c 'import json, sys; print(json.load(sys.stdin)["last_report"].get("received_at"))'
curl -fsS http://127.0.0.1:8765/api/camera |
  python3 -c 'import json, sys; camera = json.load(sys.stdin); print(camera.get("fresh"), camera.get("unique_frames"))'
```

서비스 문제는 `journalctl --user -u printowl.service -n 50`으로 확인합니다. SQLite 이력은 `~/.local/share/printowl/print_guardian.sqlite3`에 저장됩니다.

## 외부 접속과 재부팅 후 실행

Ubuntu에서 `tailscale serve status`로 기존 HTTPS 매핑을 확인합니다. `8443`이 이 서비스에 사용할 수 있는 상태라면 아래처럼 같은 PC의 루프백 `8770`에 연결합니다. HTTPS 승인이 필요하다는 안내가 나오면 tailnet 관리자가 승인한 뒤 다시 실행합니다. `8765`는 Ubuntu 로컬 화면용입니다. [Tailscale Serve 명령](https://tailscale.com/docs/reference/tailscale-cli/serve)

```bash
tailscale serve --bg --https=8443 http://127.0.0.1:8770
```

두 클라이언트 모두 `https://home-pc.example-tailnet.ts.net:8443` 형식의 같은 주소를 사용합니다. 장비와 네트워크 이름은 Ubuntu 기기의 실제 이름을 씁니다.

| 기기 | 설정 | 전환 후 확인 |
| --- | --- | --- |
| 맥북 | printowl의 **연결 → 원격 모니터 설정**에서 주소를 저장하고 앱을 다시 엽니다. | 원격 모니터 창에서 상태와 사진을 확인합니다. |
| iPhone | **설정 → Tailscale HTTPS 주소 → 주소 저장**에서 같은 주소를 저장합니다. | Wi-Fi를 끄고 맥북과 같은 작업의 진행률과 카메라 갱신을 확인합니다. |

사용자가 로그인하기 전부터 서비스를 시작하려면 기기 소유자가 그 Ubuntu 계정에 `loginctl enable-linger "$USER"`를 승인합니다. `loginctl show-user "$USER" -p Linger`에서 `Linger=yes`를 확인한 뒤, 예정된 재부팅 후 사용자 서비스와 iPhone의 새 데이터 수신을 다시 확인합니다. [systemd 로그인 관리자 매뉴얼](https://www.freedesktop.org/software/systemd/man/latest/loginctl.html)

## 자동 비전 감시 선택 사항

작업을 준비하는 동안에는 정상 채움과 빈 베드를 섣불리 판독하지 않도록 첫 레이어 보고를 기다립니다. 레이어가 보고되지 않으면 영상 판독은 시작되지 않습니다.

녹화와 보조 모델은 기본으로 꺼져 있습니다. `ubuntu check`에서 OpenCV와 NumPy를 찾지 못하면 서비스를 실행하는 가상 환경에 두 라이브러리가 있는지 확인하세요. 보조 모델을 쓰지 않는 경우 `scout`을 `false`로 둡니다. 선택할 때만 소유자 전용 파일 `~/.config/printowl/monitor.json`을 만듭니다. 아래 설정은 녹화만 켭니다.

```json
{"record": true, "scout": false}
```

녹화하려면 `~/.local/share/printowl/videos` 폴더를 권한 700으로 미리 만듭니다. 녹화 중 여유 공간이 5 GiB 미만이면 저장을 중단합니다. 보조 모델을 켜려면 OpenCV와 NumPy, 기존 파일과 SHA-256이 일치하는 `~/.local/share/printowl/obico.onnx`가 필요합니다. 배포 묶음에는 가중치와 개인 사진이 들어 있지 않습니다. 두 기능 모두 변경 후 `ubuntu check`로 입력을 검사하세요.

진행률과 카메라 수신을 확인한 뒤 Ubuntu의 로컬 Ollama에서 `qwen3.5:9b-q4_K_M`을 설치해 자동 비전 감시를 시험할 수 있습니다. printowl은 같은 PC의 `127.0.0.1:11434`로 판독을 요청합니다. 정상 출력의 새 프레임을 판독하는지 먼저 확인합니다. [Linux용 Ollama](https://docs.ollama.com/linux)

## 기존 외기 지역 등록

Ubuntu의 로컬 대시보드에서 **설정 → 외기 지역**에 이전 설정의 지역 이름과 위·경도를 입력합니다. **출력 전 점검**을 열어 기온, 습도, 강수량과 조회 시각을 확인합니다. 같은 호스트의 Tailscale HTTPS 화면에도 이 외기 카드가 표시됩니다.

## 경고 판정과 선택형 학습

```mermaid
flowchart LR
    A[경고 당시 사진] --> B[정상 확인]
    A --> C[실제 엉킴 확인]
    B --> D[사진과 자동 학습]
    C --> D
    E[일반 실패 등록] --> D
```

같은 출력 구간에서 정상으로 확인한 사진을 최대 8장까지 비교합니다. 두 새 사진 모두 같은 정상 예시와 비슷할 때만 풀린 필라멘트 경고를 보류합니다. 변화가 보이거나 비교할 수 없으면 경고를 다시 열고 이유를 표시합니다. 정상 예시와 비슷하게 보이는 실제 엉킴은 놓칠 수 있으니 카메라도 확인하세요. 사진 비교에는 서버의 NumPy와 OpenCV가 필요합니다.

선택형 Ubuntu 학습은 서로 다른 정상 출력이 2건 이상이면 엉킴 사례가 부족해도 기존 공개 학습 자료로 보충할 수 있습니다. 출력 단위로 학습과 평가를 분리합니다. 운영 모델은 자동 교체하지 않습니다.

ntfy가 서버 요청을 수락했더라도 휴대폰에 표시됐는지는 직접 확인하세요. Android에서는 설정의 **ntfy 구독 안내**와 **ntfy 시험 알림**을 이용하세요. 직접 알림을 함께 켜면 중복될 수 있습니다.

**경고 사진을 기준으로 판단하세요.** Mac 원격 화면, iPhone, Android에서 정상으로 표시하면 해당 경고의 반복 알림이 끝납니다. 같은 출력에서 다른 경고가 생길 수 있습니다. 실제 엉킴으로 표시하면 사진을 저장하고 경고를 유지합니다. 두 선택 모두 프린터를 제어하지 않습니다.

**기본 서버에 포함된 기능**은 확인 사진 보관, 분류별 장수 및 마지막 학습 완료 시각 표시입니다. 일반 실패 사진은 엉킴 학습에서 제외합니다. 배포용 Ubuntu 압축 파일은 학습 프로그램이나 타이머를 설치하지 않습니다. [학습 환경 구성](https://github.com/SHAWNLIM91/printowl/blob/v0.5.9/docs/LEARNING.md)은 실험용 소스와 별도 모델을 사용합니다. 자정 점검을 통과해도 운영 모델은 바뀌지 않습니다.

**작업 상태 미수신**은 온도와 카메라가 갱신되어도 발생할 수 있습니다. 기본 수집기는 프린터가 보낸 상태를 기다립니다. 별도 구성에서만 전체 상태 요청을 사용합니다. 응답이 없으면 대기로 추정하지 않습니다.
