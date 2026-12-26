# velvet 계획

Houdini 22 안에서 Marvelous Designer처럼 옷을 만드는 도구의 현재 상태와 다음 할 일이다.

- 작성일: 2026-12-27
- 자세한 설계, 측정, 근거: [research/garment_studio_plan.md](../research/garment_studio_plan.md)(2026-11-18까지의 기록), [research/garment_performance.md](../research/garment_performance.md)(솔버 성능 연구)
- MD와의 기능별 비교: [md_comparison.md](md_comparison.md)

## 1. 원칙

1. **Houdini 방식으로 만든다.** 패턴은 지오메트리이고 작업 하나는 노드 하나다. 패널·변·재봉 정보는 속성으로 흐르고, 조작은 노드의 파라미터와 뷰어 스테이트로 한다. Houdini 안에 별도 앱을 만들지 않는다.
2. **조작은 MD를 따른다.** 도구를 만들거나 고칠 때 MD 공식 매뉴얼의 해당 글을 읽고 같은 동작, 같은 키(패턴 H S A Z X V C G, 재봉 N M B), 같은 화면 표시를 만든다. 다른 점은 [md_comparison.md](md_comparison.md)에 적는다.
3. **편집은 즉시 보여야 한다.** 편집 하나에 몇 초씩 걸리는 시뮬레이션을 묶지 않는다. 재봉과 패턴 수정은 밀리초 안에 돌아오고 옷 뷰에 바로 보여야 한다.
4. **속도 하한.** 5.5천 점 옷을 끌 때 솔버 초당 11~13프레임, 입력에서 반영까지 0.2초가 하한이다. 다른 프로그램이 GPU를 쓰는 평소 작업 상태에서 잰 값이다. 이보다 느려지는 변경은 그 사실을 먼저 밝힌다.
5. **모든 주장에 근거를 단다.** [실측](hython), [실측 GUI](열린 Houdini), [문서], [미검증] 중 하나로 표시하고 프로브 스크립트와 출력을 `research/garment_probes/`에 남긴다.

## 2. 현재 상태 (2026-11-18 이후 바뀐 것 없음)

### 노드

| 노드 | 하는 일 |
|---|---|
| Garment Pattern | 뷰포트에서 패널을 그리고 고친다(스테이트 `garment_pattern_edit`). 점마다 다시 쓰지 않는 번호를 줘서 재봉이 변을 번호로 가리킨다 |
| Garment Edges | Curve 노드로 그린 윤곽을 변 곡선으로 나눈다(Garment Pattern 대신 쓰는 경로) |
| Garment Cut | 패널을 선으로 자른다(선은 숫자로 입력) |
| Garment Sew | 재봉 목록. 스테이트 `garment_sew_pick`(Segment Sewing N, Edit Sewing B) |
| Garment Mesh | 패널을 삼각형 메시로 만들고 재봉 점 쌍을 정한다. Edge Length가 해상도 |
| Garment Sim | Newton Style3D 솔버 프로세스를 띄워 재봉 당기기, 드레이핑, 끌기를 실시간으로 한다(기본 경로) |
| Garment Shape | Vellum Drape 결과를 Newton으로 끄는 예전 경로. `make_chain(solver="vellum")`에서만 쓴다 |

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
- 실제 아바타(지금까지는 팔 없는 타원체).

## 3. 다음 할 일

아래 순서는 MD 대비 공백 가운데 작업을 가장 많이 막는 것부터 늘어놓은 제안이다. 확정된 일정은 아니다.

| 순서 | 일 | 이유 | 완료 기준 |
|---|---|---|---|
| 1 | 실제 입력으로 검증 | 단축키와 우클릭 메뉴가 사람 손에서 동작하는지 모른다. 이후 모든 도구의 전제다 | 손으로 H S A Z X V C N B, Del, Esc, Ctrl+B, Enter, 우클릭 메뉴를 눌러 기록과 같은 결과. 한글 입력 상태도 확인 |
| 2 | 배치 (Arrangement Points) | 새로 그린 패널을 몸 둘레에 놓을 수 없어서 새 옷을 만들 수 없다 | 새 패널을 고르고 몸 둘레의 점을 눌러 놓은 뒤 재봉하면 드레이핑된다 |
| 3 | 구간 재봉 | 재봉 한쪽이 변 전체라서 Free Sewing, 1:N, M:N, 한 선분에 재봉 여러 개가 막혀 있다 | 재봉 데이터를 변 ID + 구간으로 바꾸고 MD의 Free Sewing(M), M:N을 같은 조작으로 |
| 4 | 내부 선 (G)과 선으로 자르기 | Cut & Sew, 다트, 주름의 바탕이다 | 패널 안에 선을 긋고 우클릭으로 Cut, Cut & Sew |
| 5 | 원단 물성 | 지금은 Newton 예제 값 고정. 같은 옷이 Vellum보다 4~6 cm 낮게 걸린다 | Garment Sim에 Stretch, Bend, Density, Friction 파라미터와 프리셋 몇 개 |
| 6 | 핀 (W) | 형태를 잡을 때 필요하다 | 끌기 도구에서 W+클릭으로 핀 생성·삭제 |
| 7 | 패턴 도구 마무리 | Transform의 크기·회전, 상자 선택, 수치 입력 창이 없다 | [md_comparison.md](md_comparison.md)의 "일부" 항목이 "만듦"이 된다 |
| 8 | 평소 부하에서 속도 재측정 | 하한은 GPU를 다른 프로그램과 나눠 쓰는 상태 기준이다 | VRChat 등을 띄운 상태에서 5.5천 점 끌기를 재서 하한과 비교 |

## 4. 하지 않는 것

리토폴로지, FBX·USD 출력, 스킨 웨이트, 부자재(단추, 지퍼, 톱스티치), 구멍 있는 패널. 요청 범위 밖이다(계획서 7장).

## 5. 위치와 실행 환경

- 이 저장소의 `houdini/` 폴더가 Houdini 패키지 경로다. `velvet.json`을 Houdini의 `packages` 폴더(예: `Documents/houdini22.0/packages`)에 두면 시작할 때 에셋, 셸프, 뷰어 스테이트가 읽힌다.
- Newton 솔버 환경은 저장소 밖 `%LOCALAPPDATA%\HoudiniAI\newton_env`에 있다(Python 3.13, newton 1.8.0, warp-lang 1.19.0, `houdini/newton_requirements.txt`). 다른 위치를 쓰려면 환경 변수 `NEWTON_PYTHON`에 그 `python.exe`를 적는다.
- 이 코드는 2026-12-27에 HoudiniAI 저장소에서 옮겨 왔다. 옮기기 전의 기록(`research/` 안의 `.out` 파일)에는 예전 경로 `G:/Dev/HoudiniAI`가 남아 있다. 프로브 스크립트의 경로는 이 저장소에 맞게 고쳤다.
