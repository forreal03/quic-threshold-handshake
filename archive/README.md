# 이전 단계

이 폴더는 이전 단계의 것을 모은다. 이전 단계에서는 키를 쪼갠 구성끼리 비교했다. signer 선택 방법(fixed, fastest, first, hedge, load), 여유 요청, signer와 연결하는 방식, signer 수와 CPU 수에 따른 처리율을 측정했다. 현재 단계(키를 쪼갠 구성과 일반 서버의 비교, E1~E6)는 저장소 맨 위의 [README](../README.md)에 있다.

내용은 옮기기 전과 같다. 경로만 바뀌었고, 문서 안의 명령과 링크는 새 경로로 고쳤다. 옛 경로와 새 경로의 대응은 [docs/paths.md](../docs/paths.md)에 있다.

| 경로 | 내용 |
| --- | --- |
| `docs/` | 문제 정의, 실험 설계, 선행 연구, 단계 1~3의 결과 문서, 결과 종합, 작업 일지, 이전 README(`legacy-readme.md`), 이전 발표 대본(`legacy-script.md`) |
| `results/` | 단계 1~3의 측정 결과. 폴더 이름의 날짜는 측정일이다 |
| `scripts/` | 이전 단계에서만 쓴 집계 스크립트와 처리율 측정 실행기(`run_bench_procs.py`), 측정 묶음의 셸 스크립트(`campaigns/`) |
| `paper/` | 논문 초안(`paper.md`)과 그림. `paper/build.sh`가 그림과 PDF를 만든다 |
| `slides/` | 이전 발표 자료(`slides.pptx`)와 그것을 만드는 `build.py` |

이전 단계의 측정 실행기 중 지금도 쓰는 것(`run.py`, `run_sign.py`, `run_procs.py`)과 공통 집계 함수(`analyze.py`)는 `experiments/`와 `analysis/`에 있다. `scripts/`의 스크립트는 저장소 루트에서 실행한다. 예:

```sh
python3 archive/scripts/analyze_repeat.py RUN_DIR   # RUN_DIR에 CSV를 쓴다. 저장소 결과 폴더의 사본에 돌린다
bash archive/scripts/campaigns/scaling.sh BIN_DIR RESULTS_ROOT KEYS_DIR COMMIT run1
```
