# printowl 변경 이력

[프로젝트 소개](README.md) · [전체 릴리스와 다운로드](https://github.com/SHAWNLIM91/printowl/releases) · [상시 서버 설치와 사용법](docs/ALWAYS_ON.md)

출력 전 점검부터 원격 감시, 스풀 관리와 실패 사례 비교까지의 기록입니다. 0.4.0부터 0.5.3까지의 개발 내역은 0.5.3에 모았습니다. 이전 공개 버전은 당시 소스와 배포 파일로 연결됩니다.

| 개발 기록 | 이 글에서 다루는 질문 |
| --- | --- |
| [0.5.3 · 실제 엉킴 알림과 실패 사례](docs/releases/0.5.3.md) | 휴대폰으로 어떤 알림이 왔고, 저장한 사진은 다음 판독에 어떻게 쓰일까요? |
| [0.2.2 · AI Agent 개별 프로젝트 제출문](docs/releases/0.2.2.md) | 어떤 불편에서 시작했고, AI의 오판을 어떻게 다뤘을까요? |
| [0.3.0 · 추가 개발과 실사진 검증](docs/releases/0.3.0.md) | 잔량 차감과 정비 알림을 어떻게 구현했고, 실사진에서 무엇을 놓쳤을까요? |


## 0.5.9 · 정상 확인한 장면이 다시 보이면

- 같은 출력 구간에서 정상으로 확인한 사진을 최대 8장까지 비교합니다. 두 새 사진 모두 같은 정상 예시와 비슷할 때만 풀린 필라멘트 경고를 보류합니다. 변화가 보이거나 비교할 수 없으면 경고를 다시 열고 이유를 표시합니다. 정상 예시와 비슷하게 보이는 실제 엉킴은 놓칠 수 있으니 카메라도 확인하세요. 사진 비교에는 서버의 NumPy와 OpenCV가 필요합니다.
- 선택형 Ubuntu 학습은 서로 다른 정상 출력이 2건 이상이면 엉킴 사례가 부족해도 기존 공개 학습 자료로 보충할 수 있습니다. 출력 단위로 학습과 평가를 분리합니다. 운영 모델은 자동 교체하지 않습니다.
- Mac·iPhone·Android에서 다시 경고한 이유와 자정 학습 대기 사유를 확인할 수 있습니다. 소스 설치자는 서버와 선택형 학습 도구를 함께 갱신하세요.

## 0.5.8 · 정상 확인 후 재검사와 Android 알림

- 정상 확인 후 90초 동안 같은 출력 구간의 풀린 필라멘트 경고를 다시 검사합니다. 연속 두 장 모두 방금 확인한 사진과 비슷할 때만 새 경고를 보류합니다. 큰 변화가 보이거나 비교할 수 없으면 기존 판정 절차를 따릅니다. 작은 엉킴이 비슷하게 보이면 알림이 늦어질 수 있습니다. 이 기능에는 서버의 NumPy와 OpenCV가 필요합니다.
- Mac·iPhone·Android에서 선택한 프린터와 현재 주제의 최근 7일간 ntfy 경고 발송 기록을 최대 8건까지 봅니다. 휴대폰 수신 여부는 직접 확인하세요.
- Android에 ntfy 구독 안내와 시험 알림, 사용자가 시작하는 2시간 직접 알림을 추가했습니다.
- 정상 오탐을 다시 학습하는 [로컬 실험](docs/LEARNING.md)을 추가했습니다. 학습 사진과 개인용 모델은 배포 파일에서 제외합니다. 운영 모델과 자정 학습의 기본 설정은 유지합니다.

## [0.5.7](https://github.com/SHAWNLIM91/printowl/releases/tag/v0.5.7) · 경고 사진 확인과 자정 학습

- Mac 원격 화면, iPhone, Android에서 경고를 일으킨 사진을 확인하고 정상 또는 실제 엉킴으로 기록합니다. 정상은 그 경고의 반복 알림을 끝냅니다. 엉킴은 알림을 유지합니다.
- 프린터별로 정상·엉킴·일반 실패 장수와 마지막 학습 완료 시각을 표시합니다. 일반 실패는 학습에서 제외합니다.
- [Ubuntu용 선택형 학습](docs/LEARNING.md)은 새 자료를 자정에 확인합니다. 출력별로 학습과 평가를 분리하고 자원이 부족하거나 출력이 시작되면 학습을 중단합니다. 운영 모델은 유지합니다.
- 한 대의 P1S에서 재접속 후 고정된 전체 상태 요청과 실제 완료 응답을 확인했습니다. 일반 설치에서는 요청을 보내지 않습니다. 상태가 불분명하면 학습을 보류합니다.

## [0.5.6](https://github.com/SHAWNLIM91/printowl/releases/tag/v0.5.6) · Ubuntu 서버와 Android 개발판

- [Ubuntu 설치 안내](README.ko.md#ubuntu-서버-설치)에 배포 파일 검증과 사용자 서비스 설정을 추가했습니다. 실제 P1S 한 대에서 Ubuntu 서버의 실시간 상태와 카메라 갱신을 확인했습니다. 맥에서 HTTPS 응답과 사진 두 장을 확인했고, iPhone에서도 서버 버전과 갱신되는 화면을 확인했습니다.
- [Android 8.0 이상용 개발판](android/README.md)에 오프라인 데모, 원격 출력 화면, 작업 이력, 스풀·정비 기록, 실패 사례 관리를 추가했습니다. 모의 환경과 합성 응답으로 시험했고 실기 검증은 남아 있습니다.
- `printowl ubuntu check`로 장비 접속 없이 설정을 검사합니다. `printowl ubuntu serve`는 기존 Mac과 iPhone 앱에 같은 소유자 전용 주소를 제공합니다. 로컬 녹화와 보조 판독을 선택할 수 있습니다.
- Windows 업데이트 빌드에 `--after-print`를 추가했습니다. 선택하면 모든 등록 프린터에서 작업 종료 또는 대기를 확인한 뒤 서버 교체를 시작합니다.

## 0.5.5 · 확인 판독 분리 (0.5.6에 포함)

- 첫 판독에는 저장한 사례를 사용할 수 있습니다. 이상을 의심하면 다음 사진을 저장 사례 없이 다시 읽습니다. 출력물 이탈은 같은 작업의 기준 사진으로 위치를 비교할 수 있습니다.
- 서로 다른 사진 두 장에서 같은 이상을 확인해야 경고를 엽니다. 기존 알림 기준과 장비 제어 설정은 유지합니다.

## [0.5.4](https://github.com/SHAWNLIM91/printowl/releases/tag/v0.5.4) · 독립 저장소와 공개 기여

- [printowl](https://github.com/SHAWNLIM91/printowl)에서 개발을 이어갑니다. [이전 릴리스](https://github.com/SHAWNLIM91/portfolio/releases)는 포트폴리오에 남겼습니다.
- 영어와 한국어 소개, 실행 안내, 오류·제안·호환성 양식과 [기여 가이드](CONTRIBUTING.md)를 추가했습니다.
- [GPL-3.0-only](LICENSE)를 적용하고 설치 패키지에 라이선스와 고지를 포함합니다. 웹 푸시의 프로젝트 연락처를 새 저장소 주소로 바꿨습니다.
- 감지 기준과 실제 장비의 알림 전용 동작은 0.5.3과 같습니다.

## [0.5.3](docs/releases/0.5.3.md) · 실패 사례를 다시 보는 방법

| 버전 | 달라진 점 |
| --- | --- |
| 0.5.3 | Mac과 iPhone에서 선택한 프린터의 실패 사진과 등록 시각을 최신순으로 네 장씩 봅니다. |
| 0.5.2 | 현재 카메라 화면이나 선택한 사진을 프린터별로 최대 300장 보관합니다. 중복을 제외하고 다음 로컬 판독에 한 장을 참고합니다. |
| 0.5.1 | 보조 감시를 설정한 Windows 서버가 첫 레이어부터 판독합니다. 같은 출력에서 엉킴이 세 번 연속 의심되면 카메라 확인을 요청합니다. 녹화와 판독 상태를 구분합니다. |
| 0.5.0 | [보조 모델과 화면 변화 검사](docs/ALWAYS_ON.md#scout)로 다음 로컬 판독 시점을 앞당깁니다. |
| 0.4.2 | Windows에서 출력별 영상과 판독 이력을 남기고, 엉킴·들뜸·이탈과 감시 중단을 구분합니다. |
| 0.4.1 | [BLE 보관함 센서](docs/ALWAYS_ON.md#drybox)를 스풀에 연결하고 최근 24회 온습도, 습도 상한과 수신 지연을 봅니다. |
| 0.4.0 | [홈 화면 웹앱](docs/ALWAYS_ON.md#clients)에서 프린터를 선택하고 작업 기록을 수정하거나 웹 푸시를 설정할 수 있습니다. |

## [0.3.0](https://github.com/SHAWNLIM91/portfolio/releases/tag/printowl-v0.3.0) · 스풀 잔량과 정비 알림

2026-12-14 · [이전 버전과 비교](https://github.com/SHAWNLIM91/portfolio/compare/printowl-v0.2.2...printowl-v0.3.0) · [소스](https://github.com/SHAWNLIM91/portfolio/tree/printowl-v0.3.0/printowl)

- **출력 전**　개봉·건조 후 경과일과 보관함 습도를 확인합니다. Bambu Lab PLA Basic, PETG HF, ASA의 제품별 기준을 적용합니다.
- **출력 중**　보고된 AMS 슬롯이나 외부 공급 위치로 스풀을 연결합니다. Mac에서는 단일 플레이트·단일 소재 3MF에서 예상 사용량을 읽고 iPhone에서는 직접 입력할 수 있습니다.
- **출력 후**　같은 작업의 완료를 확인하면 저장한 사용량을 한 번 차감합니다. 공급이 달라지거나 관측이 끊겨 완료를 확인할 수 없으면 보류합니다.
- **정비와 접속**　사용자가 정한 부품별 정비 주기에 맞춰 화면과 ntfy로 알립니다. 원격 연결이 끊기면 Tailscale과 서버 확인 방법을 안내합니다.
- **검증**　전체 자동화 시험 306건, 공개 소스 시험 277건이 통과했습니다. [공개 실사진 26장 평가](docs/VISION_EVALUATION.md)에서는 엉킴 9장을 모두 놓쳤습니다. 알림이 없어도 카메라를 직접 확인하세요.

## [0.2.2](https://github.com/SHAWNLIM91/portfolio/releases/tag/printowl-v0.2.2) · 경고 사진과 정상 확인

2026-12-14 · [이전 버전과 비교](https://github.com/SHAWNLIM91/portfolio/compare/printowl-v0.2.0...printowl-v0.2.2) · [소스](https://github.com/SHAWNLIM91/portfolio/tree/printowl-v0.2.2/printowl)

- 경고 당시 사진과 실시간 영상을 비교할 수 있습니다. 오탐을 정상으로 표시하면 해당 경고의 반복 알림을 종료하고 같은 프린터의 다음 판독에 정상 예시 한 장을 제공합니다.
- 5분 간격 최대 6회 알림과 30분 뒤 동일 작업인지 다시 확인하는 절차를 시험했습니다. 자동 일시정지 동작은 모의 장비에서만 검증했습니다.
- 전체 시험 292건과 공개 소스 시험 263건이 통과했습니다. [당시의 기획과 검증 범위](docs/releases/0.2.2.md)를 제출문에서 읽을 수 있습니다.

## [0.2.0](https://github.com/SHAWNLIM91/portfolio/releases/tag/printowl-v0.2.0) · 여러 대의 P1S 관리

2026-12-14 · [이전 버전과 비교](https://github.com/SHAWNLIM91/portfolio/compare/printowl-v0.1.18...printowl-v0.2.0) · [소스](https://github.com/SHAWNLIM91/portfolio/tree/printowl-v0.2.0/printowl)

- 집 서버 한 대에서 여러 P1S를 수집하고 Mac과 iPhone에서 각각 프린터를 선택할 수 있습니다.
- 카메라, 작업, 알림과 정비 이력을 프린터별로 분리했습니다. 같은 작업 ID를 가진 모의 프린터 두 대로 확인했습니다.

## [0.1.18](https://github.com/SHAWNLIM91/portfolio/releases/tag/printowl-v0.1.18) · 집에 두는 상시 서버

2026-12-14 · [이전 버전과 비교](https://github.com/SHAWNLIM91/portfolio/compare/printowl-v0.1.14...printowl-v0.1.18) · [소스](https://github.com/SHAWNLIM91/portfolio/tree/printowl-v0.1.18/printowl)

- 노트북을 들고 외출해도 집에서 수집이 계속되도록 Windows 상시 서버 설치 절차와 그림 가이드를 추가했습니다.
- Mac과 iPhone에서 정비 시간을 수정하고 같은 기록을 확인할 수 있습니다. iPhone이 잠긴 상태에서 ntfy 테스트 알림을 확인했습니다.

## [0.1.14](https://github.com/SHAWNLIM91/portfolio/releases/tag/printowl-v0.1.14) · 앱 호환성과 서버 업데이트

2026-12-11 · [이전 버전과 비교](https://github.com/SHAWNLIM91/portfolio/compare/printowl-v0.1.10...printowl-v0.1.14) · [소스](https://github.com/SHAWNLIM91/portfolio/tree/printowl-v0.1.14/printowl)

- iPhone에 서버 버전과 기능 호환성을 표시하고 월별 작업 기록, 스풀 등록, 경고 정상 확인을 지원했습니다.
- 선택형 APNs 알림과 실패 시 복원 기능이 있는 Windows 업데이트 도구를 추가했습니다. 당시 APNs 전달 경로와 복원은 모의 환경에서 시험했습니다.

## [0.1.10](https://github.com/SHAWNLIM91/portfolio/releases/tag/printowl-v0.1.10) · 첫 공개

2026-12-10 · [소스](https://github.com/SHAWNLIM91/portfolio/tree/printowl-v0.1.10/printowl)

- 실제 P1S의 진행률, 레이어, 온도와 카메라를 Mac과 iPhone에서 확인하고, Tailscale을 통해 집 밖에서도 조회했습니다.
- Ollama에서 서로 다른 프레임의 엉킴 징후를 비교했습니다. 정상 출력은 실제 장비에서 확인했고 반복 이상은 합성 입력으로 시험했습니다.
