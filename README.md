# 컴퓨터그래픽스 Project 3

**202255657 김성민**

Python과 OpenGL로 구현한 3D 마을 전투 게임이다. NPC와 대화해 장비와 스킬을 강화하고,
중앙 석상에서 전투를 시작해 잡몹과 보스를 상대한다.

## 1. 실행 환경

- Python **3.10 이상**
- **OpenGL 3.3 Core**를 지원하는 그래픽 환경
- Python 패키지: `pygame-ce`, `PyOpenGL`, `numpy`
- 권장 패키지 관리 도구: `uv`

패키지 버전 조건은 `python/pyproject.toml`, 잠금 파일은 `python/uv.lock`에 있다.
처음 의존성을 설치할 때는 인터넷 연결이 필요하다.

## 2. 실행 방법

압축을 해제한 **프로젝트 폴더에서 터미널을 열고** 다음 명령을 실행한다.
`assets/`와 `scene.json`은 프로젝트 폴더에 그대로 두어야 한다.

### 방법 A: uv 사용

Python과 uv가 설치되어 있다면 다음 순서로 실행한다.

```powershell
cd python
uv sync
uv run main.py
```

두 번째 실행부터는 `python` 폴더에서 `uv run main.py`만 실행하면 된다.

### 방법 B: uv 없이 실행 (Windows)

Python이 설치되어 있고 `python` 명령을 사용할 수 있다면 다음 방법도 가능하다.
프로젝트 폴더에서 실행한다.

```powershell
cd python
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install "pygame-ce>=2.5" "PyOpenGL>=3.1.7" "numpy>=1.26"
.\.venv\Scripts\python.exe main.py
```

이 방법은 가상환경을 별도로 활성화하지 않아도 된다.
다음 실행부터는 `python` 폴더에서 `.\.venv\Scripts\python.exe main.py`를 실행한다.

## 3. 조작 방법

| 입력 | 동작 |
| --- | --- |
| W / A / S / D | 카메라 방향을 기준으로 이동 |
| Shift | 달리기 |
| 마우스 왼쪽 드래그 | 카메라 회전 |
| 마우스 휠 | 확대 / 축소 |
| 바닥 또는 미니맵 클릭 | 선택한 위치로 이동 |
| NPC 또는 석상 클릭 / R | 5m 이내 대상과 상호작용. R은 가장 가까운 대상 선택 |
| F | 공 투척. 다음 투척까지 1.5초 대기 |
| Q | 바라보는 방향으로 돌진. 쿨타임 2초 |
| E | 강아지가 사거리 안의 가장 가까운 적에게 몸통박치기. 쿨타임 10초 |
| Esc | 대화·상점 닫기. 대화 중이 아니면 게임 종료 |
| M | 소리 켜기 / 끄기 |
| B | 충돌 영역 표시 켜기 / 끄기 |
| F12 | 현재 화면을 PNG로 저장 |
| H | **테스트용**: 플레이어 HP 25 감소 |

대화와 상점은 마우스로 버튼을 선택한다. 게임 오버 화면에서는 **다시 시작** 버튼을 클릭한다.

## 4. 게임 진행 및 현재 설정

1. 상인 가까이에서 클릭 또는 R을 눌러 상점을 이용한다.
2. 중앙 석상 가까이에서 클릭 또는 R을 눌러 전투를 시작한다.
3. **여기서는 테스트용으로 잡몹 3마리만 편성하였다.** 각 잡몹의 HP는 100이다.
4. 잡몹은 주변을 순찰하다 플레이어를 감지하면 추적·공격한다.
5. 잡몹을 모두 처치하면 **HP 1,000 보스**가 등장한다. 전투 중 중복 소환은 불가능하다.
6. 잡몹은 **300G**, 보스는 **1,000G**를 떨어뜨린다. 1.5m 이내에서 자동으로 줍는다.
7. 보스를 처치하면 전투가 완료되며 석상에서 다시 도전할 수 있다.

- **HP**: 최대 100. 0이면 GAME OVER가 표시된다. 다시 시작하면 시작 위치에서 부활하며 전투는 초기화된다.
- **공**: 최대 15발. 소모 후 5초가 지나면 15발로 전부 충전된다. 명중 피해는 20이고, 첫 적에게 명중하면 사라진다. 빗나간 공은 3초 후 사라진다.
- **상인 1**: 이동 속도 증가 운동화(50G), 공 던지기 속도 증가 장갑(80G)을 판매한다.
- **상인 2**: 돌진과 몸통박치기를 각각 10단계까지 강화한다. 단계별 비용은 100G부터 1,000G까지 100G씩 증가한다.
- **골드**: 상점별 초기 잔액은 각각 200G이며 별도로 관리한다. 주운 골드는 상인 2의 강화용 잔액에 들어간다.
- **부활과 저장**: 부활해도 구매한 장비·강화·획득 골드는 유지된다. 게임을 종료하면 초기화되며 별도 저장 기능은 없다.
- 강아지가 공을 추적·물어오는 기능은 비활성화되어 있다. E 몸통박치기는 사용할 수 있다.

## 5. 주요 파일

```text
프로젝트 폴더/
├─ README.md             실행 방법과 조작 안내
├─ .git/                 Starter Pack 첫 커밋부터의 개발 기록
├─ scene.json            마을과 모델 배치
├─ assets/               모델, 텍스처와 사운드
├─ python/
│  ├─ main.py            게임 실행, 입력과 전체 상태 관리
│  ├─ renderer.py        OpenGL 렌더링
│  ├─ dialogue.py        NPC 대화 시점과 상점 UI
│  ├─ actors.py          플레이어와 강아지
│  ├─ physics.py         공과 충돌 판정
│  ├─ skills.py          Q/E 스킬과 피해 처리
│  ├─ encounter.py       석상 전투, 적 AI와 보스 진행
│  ├─ loot.py            골드 드롭과 획득
│  ├─ shop.py            장비 구매와 스킬 강화
│  ├─ hud.py             HP, 탄약, 스킬과 골드 표시
│  ├─ minimap.py         미니맵
│  ├─ pyproject.toml     Python 의존성 설정
│  └─ uv.lock            의존성 잠금 파일
└─ docs/                 기능별 설명
```

제출 작품의 실행 대상은 **`python/main.py`**이다. `web/`에는 Starter Pack의 웹 트랙이 남아 있다.
Starter Pack에서 제공한 모델과 기본 렌더링을 활용했으며 에셋 정보는 [ASSETS.md](ASSETS.md)를 참고한다.

## 6. 테스트 실행

`python` 폴더에서 실행한다.

```powershell
uv run python -m unittest test_loot test_encounter test_skills test_balls test_health test_shop
```

uv 없이 구성한 가상환경에서는 다음과 같이 실행한다.

```powershell
.\.venv\Scripts\python.exe -m unittest test_loot test_encounter test_skills test_balls test_health test_shop
```

## 7. 실행 시 확인할 사항

- `uv` 명령을 찾지 못하면 위의 **방법 B**를 사용한다.
- `ModuleNotFoundError`가 나오면 실행에 사용하는 가상환경에 의존성을 설치했는지 확인한다.
- 모델 파일을 찾지 못하면 `assets/`, `scene.json`, `python/`이 같은 프로젝트 폴더에 있는지 확인한다.
- OpenGL 컨텍스트 생성에 실패하면 그래픽 드라이버와 OpenGL 3.3 지원 여부를 확인한다.

## 8. 개발 기록과 상세 설명

`.git` 폴더에 초기 Starter Pack과 이후 개발 커밋을 보관한다.

```powershell
git log --reverse --oneline
```

저장소: https://github.com/EE-KONG/202255657_KSM_Graphics

기능별 설명: [상점](docs/shop.md), [공](docs/balls.md), [스킬](docs/skills.md), [석상 전투](docs/encounter.md), [HP](docs/health.md).
