# velvet 계획

Houdini 22 안에서 Marvelous Designer처럼 옷을 만드는 도구의 현재 상태, 목표, 다음 할 일이다.

- 작성일: 2026-12-27
- 자세한 설계, 측정, 근거: [research/garment_studio_plan.md](../research/garment_studio_plan.md)(2026-11-18까지의 기록), [research/garment_performance.md](../research/garment_performance.md)(솔버 성능 연구)
- MD와의 기능별 비교: [md_comparison.md](md_comparison.md)

## 1. 원칙

1. **Houdini 방식으로 만든다.** 패턴은 지오메트리이고 작업 하나는 노드 하나다. 패널·변·재봉 정보는 속성으로 흐른다. Houdini 안에 별도 앱을 만들지 않는다.
2. **조작은 통합 도구 하나로 한다.** 데이터는 노드에 있지만 사용자는 노드를 고르지 않는다. 2D 창에서는 패턴과 재봉 도구가 키 하나로 바뀌고, 3D 창에서는 끌기·핀·배치·3D 재봉이 한 도구 안에 있다. 도구가 필요한 노드를 찾아 쓴다.
3. **의상 고유 조작은 MD와 같게 만든다.** MD 공식 매뉴얼의 해당 글을 읽고, 설치된 MD를 직접 조작해 관찰한 뒤, 같은 동작·같은 키·같은 화면 표시·같은 수치 입력 창과 우클릭 메뉴를 만든다. 도구 이름과 메시지는 MD 영문 UI의 명칭을 쓴다. 범용 기능은 Houdini가 이미 하는 방식으로 같은 결과를 내면 된다(3.2).
4. **편집은 즉시 보여야 한다.** 편집 하나에 몇 초씩 걸리는 시뮬레이션을 묶지 않는다. 재봉과 패턴 수정은 밀리초 안에 돌아오고 옷 뷰에 바로 보여야 한다.
5. **속도 하한은 MD 실측이다.** 같은 옷(같은 패턴, Particle Distance 20 mm, 같은 아바타)을 VRChat을 띄워 둔 상태에서 MD와 velvet 양쪽으로 끌며 화면 갱신 횟수와 입력 지연을 잰다. velvet이 MD와 같거나 더 빨라야 한다. 한 겹, 겹옷(자기 충돌), 5 mm 마무리 해상도 세 경우를 각각 잰다. 이전 하한(5.5천 점, 솔버 초당 11~13프레임, 지연 0.2초)은 MD 실측이 나오면 그 값으로 바뀐다.
6. **모든 주장에 근거를 단다.** [실측](hython), [실측 GUI](열린 Houdini), [문서], [미검증] 중 하나로 표시하고 프로브 스크립트와 출력을 `research/garment_probes/`에 남긴다.

## 2. 현재 상태 (2026-12-27: Vellum 경로와 Garment Edges를 지움)

### 노드

| 노드 | 하는 일 |
|---|---|
| Garment Pattern | 뷰포트에서 패널을 그리고 고친다(스테이트 `garment_pattern_edit`). 점마다 다시 쓰지 않는 번호를 줘서 재봉이 변을 번호로 가리킨다. 내부 선·내부 도형·구멍·다트를 그리고, 내부 선을 우클릭해 패널을 자른다(Cut / Cut & Sew) |
| Garment Sew | 재봉 목록. 스테이트 `garment_sew_pick`(Segment Sewing N, Edit Sewing B) |
| Garment Mesh | 패널을 삼각형 메시로 만들고 재봉 점 쌍을 정한다. Edge Length가 해상도 |
| Garment Avatar | FBX 아바타를 읽어 피부(출력 1)와 바운딩 볼륨·배치 포인트(출력 2)를 낸다. Fit to Avatar가 관절 이름으로 기본 볼륨과 포인트를 만들고 피부에 맞춘다 |
| Garment Arrange | 패널을 배치 포인트에 놓고 볼륨을 따라 감거나, 아바타·옷 표면에 바로 놓고(Direct Positioning), 180° 뒤집는다(Flip Horizontally/Vertically). 뷰포트 상태 `garment_arrange_pick`: 패널 클릭(Shift로 여럿), 포인트 클릭, 대칭 배치, F 감는 방향, H/V 뒤집기, D Direct Positioning(Shift 회전 고정), 우클릭 메뉴의 Reset 2D/3D Arrangement(선택·전체). 시뮬레이션된 옷도 따라온다 |
| Garment Sim | Newton Style3D 솔버 프로세스를 띄워 재봉 당기기, 드레이핑, 끌기를 실시간으로 한다(기본 경로). Skin Offset, Avatar Friction, Collision Thickness, Ground, Gravity를 파라미터로 받는다. 실행 중에도 패널별로 배치 자리에 되돌린다(Reset 3D Arrangement, 속도 0) |

셸프 **Garment Chain**(`garment_tools.make_chain()`)이 패턴 오브젝트와 옷 오브젝트, 두 화면 작업 공간을 한 번에 만든다.

### 실측된 성능 (GPU 사용률 7~8%)

| 항목 | 값 |
|---|---|
| 솔버 시작 | 3.6~4.0초(세션당 한 번) |
| 재봉 클릭 → 옷에서 닫힘 | 0.33초(1,209점) |
| 끌기, 1,213점 | 솔버 초당 57.6프레임, 지연 중앙값 30 ms |
| 끌기, 5,777점 | 솔버 초당 50.6프레임, 지연 중앙값 37 ms |
| 메시가 바뀐 뒤 새 모델의 첫 프레임 | 0.66~1.11초 |
| 패턴 점을 끄는 동안 | 솔버가 못 따라옴. 손을 뗀 뒤 약 1.6초 |

다른 프로그램이 GPU를 80~97% 쓰자 스텝 시간이 9 ms에서 19~27 ms로 늘었다(저장하지 않은 실행). 평소 작업 상태에서의 정식 측정은 아직 없다.

### 확인하지 않은 것

- 실제 키보드 키, 우클릭 메뉴, 손으로 쥔 마우스. 지금까지의 확인은 스테이트 처리 함수에 만든 이벤트와 합성 입력으로 했다.
- 다른 프로그램이 GPU를 쓰는 상태에서의 속도.
- 실제 아바타 위의 옷은 머리 없는 검사에서만 확인했다. `make_chain(garment="tshirt", fbx=..., skin=...)`가 Garment Avatar(FBX 몸, Fit to Avatar로 맞춘 바운딩 볼륨 6개와 배치 포인트 40개)와 Garment Arrange(패널을 배치 포인트에 감아 놓음)로 1단계 티셔츠를 만든다. 멈출 때까지 474프레임, 재봉 간격 0.0000 m, 변 길이 비 최대 1.07, 몸 안의 점 0 [실측: `research/garment_probes/zb_tshirt.out`, 앞·옆 그림 `zb_tshirt_front.png`, `zb_tshirt_side.png`]. Garment Chain 셸프 도구의 몸은 아직 타원체이고, 열린 Houdini에서 배치를 클릭하는 도구가 없다.

## 3. 목표와 결정 (2026-12-27 확정)

목표는 MD와의 차이를 전부 없애고 본인의 실제 의상 작업에 쓸 수 있는 수준으로 만드는 것이다. 아래는 2026-12-27에 질문과 답으로 정한 내용이다.

### 3.1 범위

- **MD 매뉴얼 전체가 대상이다.** <https://www.marvelousdesigner.com/manuals>의 36개 섹션이다. 비교 기준은 설치된 MD Personal 2026.1.237과 글 단위 표를 쓰는 날의 매뉴얼로 고정한다. 그 뒤에 MD가 내는 새 기능은 넣지 않는다.
- **제외.** AI Studio, MD 내장 콘텐츠(기본 아바타와 Avatar Size Editor의 체형 데이터, Modular 블록 라이브러리, 원단 프리셋 라이브러리), Installation & Requirements·Troubleshooting·New Features 섹션, MD 전용 파일 쓰기.
- **.zprj 읽기는 만든다.** 패턴 윤곽과 내부 선, 재봉, 3D 배치, 원단 물성 값을 읽어 velvet 노드 체인으로 만들고 드레이핑은 velvet에서 다시 돌린다. 드레이핑된 형태, 아바타, 재질 텍스처는 가져오지 않는다. 경로는 `.pac` 형식의 직접 파서다. `.zprj`는 zip 컨테이너이고 안의 `.pac`은 이름과 형식이 붙은 값들의 맵 트리다. 난독화되어 있지 않다 [실측 2026-12-29: `research/garment_probes/zz_pac_probe.py`, 이 PC의 .zpac 5개와 .zprj 2개가 끝 바이트까지 읽힌다]. MD의 스크립트 API 목록(`ApiStubFiles`)에는 패턴과 재봉을 읽는 함수가 없다 [실측].
- **이전에 뺐던 것이 들어온다.** 리토폴로지, FBX·USD 출력, 스킨 웨이트, 부자재(단추, 지퍼, 톱스티치, 파이핑), 구멍 있는 패널.
- **목적지는 VRChat 아바타 의상이다.** Retopology, UV, Export의 완료 기준은 Unity에 임포트해 아바타에 입혀지는 것이다. 스킨 웨이트는 MD에 없는 기능이지만 목적지에 필요해서 만든다.
- **사용자는 본인 한 명, 이 PC다.** CUDA 고정, 설치는 README 수준이다. 다른 환경은 고려하지 않는다.

### 3.2 '같다'의 판정

| 구분 | 섹션 | 닫히는 조건 |
|---|---|---|
| 의상 고유 | 2D Pattern Shape, Edit 2D Pattern, Sewing, Edit 3D Garment, Arrangement, Select Mesh/Pin, Tack, 3D Lines, Fabric, Garment Properties, Measure, Trim, Topstitch, Puckering, Button, Zipper, Piping/Binding, Graphic | MD와 같은 조작, 같은 키, 같은 화면 표시 |
| 범용 | Window, Setting, Scene and Props, Material, Script, 렌더 | Houdini 기본 기능으로 같은 결과 |
| 결과만 맞춤 | Retopology, UV Editor, Modular, Avatar 편집, Animation | Houdini 기능으로 같은 결과. MD의 해당 창과 조작은 만들지 않는다 |

여기에 적지 않은 섹션(2D Pattern Window Environment, 3D Window Environment, Open / Save, Import / Export, Avatar의 입력과 충돌)은 글 단위 표를 쓸 때 글마다 구분을 정한다.

**예외 하나.** Space는 Houdini의 뷰 조작 키로 둔다. 시뮬레이션을 켜고 끄는 것은 Enter와 우클릭 메뉴로 하고, 비교표에 '다름'으로 남긴다.

**항목 하나를 닫는 절차.** (1) 매뉴얼 글을 읽는다. (2) MD를 cua-driver로 직접 조작해 관찰을 기록한다(`md_observed.out` 방식, 새 프로젝트에서만, 저장하지 않음). (3) 구현한다. (4) 열린 Houdini에서 실제 키와 마우스 입력으로 같은 결과를 확인한다. 사용자의 손 시험은 닫는 조건이 아니다. MD와 Houdini를 앞에 띄워야 하는 조작은 모아 두었다가 예상 시간과 함께 요청하고 승인을 받은 뒤에 한다. Houdini에서는 시험용 장면을 새로 만들어 쓴다.

### 3.3 구조

- **솔버는 Newton Style3D를 유지하고 보강한다.** GitHub 계정 ellipsi2 아래에 newton-physics/newton의 공개 포크를 만들고, 브랜치 `velvet`에 재봉 스프링, 핀, 레이어, 자기 충돌 수정을 넣는다. `houdini/newton_requirements.txt`가 그 브랜치의 커밋을 가리킨다. 업스트림에 PR은 올리지 않는다. 지금의 실행 중 함수 바꿔치기(`garment_link.py`)는 포크로 옮기면서 없앤다.
- **여러 벌은 한 프로세스, 한 모델이다.** Garment Sim이 여러 벌의 패널을 받고 솔버 프로세스 하나가 모든 옷을 한 모델로 푼다. MD의 Layer, Freeze, Deactivate는 패널 속성으로 솔버에 전달한다.
- **원단 물성은 MD의 이름과 단위를 쓴다.** Fabric 속성 창의 Stretch Weft/Warp, Shear, Bending, Buckling, Density, Friction 등이다. MD 값에서 솔버 값으로의 변환은 MD에서 기준 시험(천 한 장을 모서리에 걸쳐 늘어뜨리기, 원판 위 드레이프)을 돌려 형상을 재서 보정한다. 같은 프리셋의 기준 시험 형상 차이가 천 크기의 5% 이내여야 한다.
- **예전 경로는 지운다.** Vellum 경로(Garment Shape, `make_chain(solver="vellum")`), Curve 노드 + Garment Edges로 그리는 경로, 선을 숫자로 넣는 Garment Cut이다. Garment Cut은 내부 선 우클릭 Cut이 생긴 뒤에 지운다(2026-12-28에 지웠다. 패턴 뷰에서 내부 선을 우클릭해 Cut / Cut & Sew로 자른다). 이미 만들어 둔 Vellum 체인 장면은 열리지 않게 된다. Vellum 경로와 Garment Edges는 2026-12-27에 지웠다. 셸프 도구 Garment Shape는 Garment Sim의 끌기 도구로 남기고 이름을 Drag Cloth로 바꿨다. 이 둘을 쓰던 프로브(`w_hda_test.py`, `y_tshirt.py` 등)는 조사 기록으로만 남고 지금 코드로는 돌지 않는다.

### 3.4 순서

1. **글 단위 비교표.** [md_comparison.md](md_comparison.md)를 매뉴얼의 글 하나를 한 줄로 하는 표로 다시 쓴다. 줄마다 판정 구분(3.2), 사다리 단계, 상태를 적는다. 이 표가 계약 문서이고 모든 줄이 '만듦'이 되면 끝이다. 표가 나오면 단계별 항목 배정을 한 번 확인받는다.
2. **기준 의상 사다리.** 단계마다 옷 한 벌을 처음부터 끝까지 만든다.

   | 단계 | 옷 | 이 단계에서 닫는 것 |
   |---|---|---|
   | 1 | 티셔츠 | 소매, 배치 포인트, 구간 재봉, 실제 아바타 충돌 |
   | 2 | 셔츠 | 칼라, 다트, 단추, 내부 선과 Cut |
   | 3 | 주름 스커트 | 플리츠, 고무줄, 지퍼 |
   | 4 | 후디와 바지 | 레이어, 자기 충돌, 핀, 여러 벌 |
   | 5 | 출력 | 리토폴로지, UV, 스킨 웨이트, FBX, Unity 임포트 |

3. **남은 항목.** 사다리가 끝난 뒤 표에 남은 줄을 비운다.

기준 아바타는 본인의 VRChat 아바타 Shinano(FBX, 키 1.36 m, T 포즈)다. 저장소 밖 파일이라 경로는 `tests/drape_util.py`의 `AVATAR`이고 환경 변수 `VELVET_AVATAR`로 바꾼다. 충돌 몸은 피부 부분(`name`이 `Body_base`, `Body`)만 쓰고 FBX에 든 옷, 머리카락, 귀, 꼬리는 뺀다. 피부는 목과 손목이 열린 메시라서 Newton은 안팎을 면 법선으로 가른다. 그래서 몸 삼각형은 Warp의 감는 방향(바깥에서 보아 반시계)으로 넘긴다. Houdini 순서 그대로 넘기면 옷이 몸 안으로 밀려 들어갔다(1209점 중 1188점, 깊이 최대 6 cm) [실측: 이 고침을 되돌리고 `tests/test_drape.py`를 돌림]. 닫힌 타원체에서는 Newton이 광선 홀짝으로 가르므로 이 오류가 드러나지 않았다.

### 3.5 작업 규칙

- **회귀 시험.** 기준 의상마다 헤드리스 시험 하나를 `tests/`에 둔다. 패턴에서 출력까지 끝까지 돌리고 재봉 간격, 변 길이 비, 몸 침투 점 수, 스텝 시간을 수치로 검사한다. 사다리 단계를 닫기 전에 전부 통과해야 한다. `research/garment_probes/`의 프로브는 조사 기록으로 둔다.
- **커밋과 푸시.** 사다리 단계마다 브랜치를 만들고, 표의 항목이 닫힐 때마다 커밋한다. 단계의 시험이 전부 통과하면 master에 합치고 origin에 푸시한다.
- **막혔을 때.** 서로 다른 접근 세 가지가 측정으로 실패하면 그 항목을 멈추고 실패한 접근, 측정값, 남은 선택지를 보고한다. 그 항목에 기대지 않는 다른 항목은 계속한다. 항목의 기준을 낮추거나 표에서 빼는 것은 사용자만 한다. 자기 충돌을 켰을 때 재봉이 벌어지는 문제, `.pac` 난독화, MD 이상의 속도가 이 규칙의 대상이 될 수 있다.

## 4. 하지 않는 것

AI Studio, MD 내장 콘텐츠, MD 전용 파일 쓰기, 설치·문제 해결·신기능 안내 섹션(3.1). Retopology, UV Editor, Modular, Avatar 편집, Animation의 MD식 창과 조작(3.2). 다른 PC와 다른 GPU에서의 동작. Newton 업스트림 기여.

## 5. 위치와 실행 환경

- 이 저장소의 `houdini/` 폴더가 Houdini 패키지 경로다. `velvet.json`을 Houdini의 `packages` 폴더(예: `Documents/houdini22.0/packages`)에 두면 시작할 때 에셋, 셸프, 뷰어 스테이트가 읽힌다.
- Newton 솔버 환경은 저장소 밖 `%LOCALAPPDATA%\HoudiniAI\newton_env`에 있다(Python 3.13, newton 1.8.0, warp-lang 1.19.0, `houdini/newton_requirements.txt`). 다른 위치를 쓰려면 환경 변수 `NEWTON_PYTHON`에 그 `python.exe`를 적는다.
- 이 코드는 2026-12-27에 HoudiniAI 저장소에서 옮겨 왔다. 옮기기 전의 기록(`research/` 안의 `.out` 파일)에는 예전 경로 `G:/Dev/HoudiniAI`가 남아 있다. 프로브 스크립트의 경로는 이 저장소에 맞게 고쳤다.
