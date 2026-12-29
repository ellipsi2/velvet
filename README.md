# velvet

Houdini 22 안에서 2D 패턴을 그리고, 재봉하고, 실시간 천 솔버로 입혀 보고 잡아당기는 의상 도구다. 조작은 Marvelous Designer를 따르고, 데이터는 Houdini 노드와 지오메트리 속성으로 흐른다.

- 계획과 현재 상태: [docs/plan.md](docs/plan.md)
- Marvelous Designer와의 기능 대조: [docs/md_comparison.md](docs/md_comparison.md)
- 설계 기록과 근거: [research/garment_studio_plan.md](research/garment_studio_plan.md), [research/garment_performance.md](research/garment_performance.md), [research/garment_probes/](research/garment_probes/)

## 구성

| 경로 | 내용 |
|---|---|
| `houdini/otls/garment_tools.hdalc` | 에셋: Garment Pattern, Sew, Mesh, Avatar, Arrange, Sim, Finish(출력 메시·두께·UV·재질·텍스처 굽기·내보내기) |
| `houdini/python3.13libs/garment_*.py` | 에셋 생성(`garment_tools.build_hdas()`), 체인 생성(`make_chain()`), 솔버 연결 |
| `houdini/viewer_states/garment_*.py` | 패턴 편집, 재봉, 배치, 천 끌기 뷰어 스테이트 |
| `houdini/toolbar/garment.shelf` | 셸프 도구 Garment Chain, Garment Workspace, Drag Cloth |
| `houdini/newton_requirements.txt` | Newton 솔버 환경의 패키지 버전 |
| `velvet.json` | Houdini 패키지 파일 |

## 설치

1. `velvet.json`의 `VELVET_ROOT`를 이 저장소 위치로 맞추고, Houdini의 `packages` 폴더(예: `Documents/houdini22.0/packages`)에 복사한다.
2. Newton 솔버 환경을 만든다. Houdini의 Python에는 아무것도 설치하지 않는다.

   ```
   python -m venv %LOCALAPPDATA%\HoudiniAI\newton_env
   %LOCALAPPDATA%\HoudiniAI\newton_env\Scripts\python.exe -m pip install -r houdini/newton_requirements.txt
   ```

   다른 위치에 만들었다면 환경 변수 `NEWTON_PYTHON`에 그 `python.exe` 경로를 적는다.
3. Houdini를 다시 시작하고 셸프 모음에 Garment 탭을 추가한 뒤 **Garment Chain**을 누른다.

## 헤드리스 확인

테스트는 저장소를 패키지로 읽는 `hython`에서 돌린다. 검사가 하나라도 실패하면 종료 코드가 1이다.

```
HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_chain.py
HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_layers_state.py state clone
```

섹션이 있는 테스트는 섹션 이름을 인자로 받고, 인자가 없으면 모든 섹션을 돌린다. 솔버를 띄우는 검사는 Newton 환경과 GPU가 필요하고, 그런 섹션은 한 번에 하나씩 돌린다. 각 섹션이 무엇을 검사하는지는 테스트 파일 맨 위 docstring에 있다.

| 파일 | 범위 | 솔버 없는 섹션 | 솔버를 띄우는 검사 |
|---|---|---|---|
| `test_chain.py` | Garment Chain이 만드는 체인, 솔버에 넘기는 패널과 재봉 점 쌍, Simulate, Stop |  |  |
| `test_drape.py` | 타원체와 기준 아바타 위 드레이핑, Reset 3D Arrangement |  | 전부 |
| `test_arrange.py` | Garment Arrange 배치, 배치 점, 경계 볼륨, 배치 뷰어 스테이트 |  |  |
| `test_pattern.py` | 1단계 2D 패턴 편집 |  |  |
| `test_sew_gizmo.py` | 재봉선 편집, 3D 기즈모, Pinch |  | Pinch 검사 |
| `test_sim_fabric.py` | Simulation Properties, Default Fabric, Particle Distance, Fabric List |  | `parms fabric friction air panels layers list self` |
| `test_ui_hud.py` | 표시 설정, 통계, 아바타 메뉴, Property Editor | `parms display3d avatar display2d props` | `stats` |
| `test_internals.py` | 2A: 내부 선과 도형, 구멍, 다트, Cut / Cut & Sew, Lock |  | 마지막 드레이핑 |
| `test_pattern_ops_sew.py` | 2B: 고급 2D 편집, Free / 1:N / 3D Segment Sewing, Seamline Property |  | 마지막 솔버 검사 |
| `test_fold_bond_fabric.py` | 2C: 3D 편집과 배치, 접기, Bond, 테이프, 결, Buckling | `edit3d sym fabric friction` | `grain buckle stiff fold press drape` |
| `test_button_topstitch_shirt.py` | 2D-1: 단추, 단춧구멍, 탑스티치, 2단계 셔츠 | `styles place sym fasten stitch state state3d attach` | `weight link shirt` |
| `test_obj_trim_measure.py` | 2D-2: OBJ 부자재, 아바타와 의상 측정 | `geometry styles attach transform state3d tapes` | `weight collide measure3d` |
| `test_pleats_elastic_mn.py` | 3A: 주름, Slash & Spread, Elastic, M:N 재봉 | `pleats fold pleatsew mn slash elastic` | `elasticgpu pleatsgpu mngpu` |
| `test_zipper_skirt.py` | 3B: 지퍼, 3단계 주름치마 | `create edit styles objreg solver trim3d state3d` | `zipgpu skirt` |
| `test_layers_state.py` | 4A: 겹, Freeze, Deactivate, 충돌체, 한 솔버의 여러 옷 | `state` | `layer freeze deactivate solidify shrink seam props clone multi` |
| `test_pin_tack_wind_hoodie.py` | 4B: 메시 선택, 핀, 택, 핏 맵, 바람, 관절, 4단계 후드티와 바지 | `select pins tacks tack2d fit colors wind joints` | `gpu hoodie` |
| `test_retopo_uv_bake.py` | 5A: Garment Finish의 출력 메시, 렌더 두께, UV, 재질, 텍스처 굽기 | `materials` | `drape` |
| `test_export_rig_zprj.py` | 5B: 스킨 웨이트, 가져오기와 내보내기, .zprj / .zpac 읽기 | `files` | `zprj drape` |
| `test_craft_physics.py` | 11A: 천 물리, 조각, Roll Up, Hook & Loop, 끈, 정밀 2D 도구 | `tools2d props sculpt avatar` | `skive pressure damping nonlinear steam fold velcro lace pinch` |
| `test_piping_graphic_3dpen.py` | 11B: 파이핑, 바인딩, 퍼커링, 그래픽, 3D 펜, 아바타 평면화 | `piping pucker stitch graphic bake pen3d avatar` | `drape` |
| `test_anim_modular_misc.py` | 11C: 3D 재봉, 각종 파일, 포즈와 모션, 녹화 애니메이션, 모듈 블록 | `sew3d arrange files pose modular` | `record morph keyed blocks` |

아바타가 필요한 검사는 `tests/drape_util.py`의 `AVATAR` 경로나 환경 변수 `VELVET_AVATAR`에서 아바타 FBX를 찾는다. 파일이 없으면 그 검사를 건너뛴다.

Unity에서 FBX 스킨을 확인하는 배치 스크립트는 `research/garment_probes/unity_fbx_check/`에 있다. Unity 2022.3에서 `-batchmode -executeMethod VelvetCheck.Run`으로 실행한다.

## 에셋 다시 만들기

```
hython -c "import garment_tools; garment_tools.build_hdas()"
```
