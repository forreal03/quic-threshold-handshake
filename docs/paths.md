# 옛 경로와 새 경로

2026년 12월 2일에 저장소의 폴더를 나눴다(브랜치 `restructure`). 이 문서는 옛 경로가 어디로 갔는지와, 옛 구조에서 만든 커밋을 새 구조로 옮겨 오는 방법을 적는다. 파일의 내용은 옮기면서 바꾸지 않았다. 경로를 쓰는 코드와 문서만 고쳤다. 결과 파일(`results/`, `archive/results/`)의 내용은 그대로다. 그 안의 `meta.json` 등에 적힌 명령은 측정할 때의 옛 경로를 담고 있다.

## 폴더

| 옛 경로 | 새 경로 | 무엇 |
| --- | --- | --- |
| `harness/go.mod`, `harness/go.sum` | `src/go.mod`, `src/go.sum` | Go 모듈. 모듈 경로도 `github.com/FMsongX2/quic-threshold-handshake/harness`에서 `.../src`로 바꿨다 |
| `harness/cmd/` | `src/cmd/` | client, dealer, signer, coordd, signbench, quic-go 서버, netproxy |
| `harness/internal/` | `src/internal/` | `tsig`(signer, coordinator), `coordd`(서명 daemon) |
| `harness/servers/` | `src/servers/` | aioquic, quiche, s2n-quic 서버 |
| `harness/clients/` | `src/clients/` | s2n-quic client |
| `harness/docker/`, `harness/.dockerignore` | `src/docker/`, `src/.dockerignore` | Docker 빌드 문맥은 `src/`다. Dockerfile 내용은 그대로다 |
| `harness/local/` | `experiments/local/` | `build.sh`, `build_tuning.sh`, `env.sh`, `validate.py` |
| `harness/tests/` | `tests/` | Python 단위 시험. `python3 -m unittest discover -s tests` |
| `harness/campaigns/` | `archive/scripts/campaigns/` | 이전 단계의 측정 묶음 |
| `harness/certs/`, `harness/keys/` (만들어지는 것) | `experiments/certs/`, `experiments/keys/` | `run.py`, `run_sign.py`의 기본값. git에 넣지 않는다 |
| `docs/`의 이전 단계 문서 | `archive/docs/` | 아래 "문서" 표 |
| `results/2026-11-*` | `archive/results/2026-11-*` | 이전 단계의 측정 결과 39개 폴더. 폴더 이름은 그대로다 |
| `paper/` | `archive/paper/` | 이전 단계의 논문 초안 |
| `slides/` | `archive/slides/` | 이전 단계의 발표 자료 |
| `data/`, `results/geo/`, `results/geo-docker/`, `results/geo-extra/`, `SCRIPT.md` | 그대로 | |

## Python 스크립트

| 옛 경로 | 새 경로 |
| --- | --- |
| `harness/geo_campaign.py` | `experiments/geo_campaign.py` |
| `harness/tuning_campaign.py` | `experiments/tuning_campaign.py` |
| `harness/run.py` | `experiments/run.py` |
| `harness/run_sign.py` | `experiments/run_sign.py` |
| `harness/run_local.py` | `experiments/run_local.py` |
| `harness/run_procs.py` | `experiments/run_procs.py` |
| `harness/geo_quiet.py` | `experiments/geo_quiet.py` |
| `harness/export_geo.py` | `experiments/export_geo.py` |
| `harness/placement.py` | `analysis/placement.py` |
| `harness/analyze.py` | `analysis/analyze.py` |
| `harness/analyze_geo.py` | `analysis/analyze_geo.py` |
| `harness/analyze_tuning.py` | `analysis/analyze_tuning.py` |
| `harness/compare_envs.py` | `analysis/compare_envs.py` |
| `harness/analyze_geo_records.py` | `analysis/analyze_geo_records.py` (geo-placement에서 나중에 더해짐. 합칠 때 옮겼다) |
| `harness/run_bench_procs.py` | `archive/scripts/run_bench_procs.py` |
| `harness/analyze_load.py` | `archive/scripts/analyze_load.py` |
| `harness/analyze_phase3.py` | `archive/scripts/analyze_phase3.py` |
| `harness/analyze_repeat.py` | `archive/scripts/analyze_repeat.py` |
| `harness/analyze_scaling.py` | `archive/scripts/analyze_scaling.py` |
| `harness/analyze_sign.py` | `archive/scripts/analyze_sign.py` |
| `harness/analyze_signer_qlog.py` | `archive/scripts/analyze_signer_qlog.py` |
| `harness/analyze_timeline.py` | `archive/scripts/analyze_timeline.py` |
| `harness/model.py` | `archive/scripts/model.py` |
| `harness/thin_traces.py` | `archive/scripts/thin_traces.py` |

`experiments/`와 `analysis/`의 스크립트는 서로의 모듈을 가져다 쓴다(`geo_campaign.py`가 `placement`를, `analyze_geo.py`가 `geo_quiet`를). 각 스크립트가 필요한 폴더를 `sys.path`에 더한다. 저장소 루트에서 `python3 experiments/...`, `python3 analysis/...`로 실행한다.

## 문서

| 옛 경로 | 새 경로 |
| --- | --- |
| `docs/experiment-plan.md`, `appendix-method.md`, `results-geo.md`, `results-tuning.md`, `local-environment.md` | 그대로 |
| `docs/problem-definition.md` | `archive/docs/problem-definition.md` |
| `docs/experiment-design.md` | `archive/docs/experiment-design.md` |
| `docs/related-work.md` | `archive/docs/related-work.md` |
| `docs/results-summary.md` | `archive/docs/results-summary.md` |
| `docs/worklog.md` | `archive/docs/worklog.md` |
| `docs/legacy-readme.md` | `archive/docs/legacy-readme.md` |
| `docs/legacy-script.md` | `archive/docs/legacy-script.md` |
| `docs/results-phase1-grid.md`, `results-phase1-pilot.md`, `results-phase1-s2n.md` | `archive/docs/` 같은 이름 |
| `docs/results-phase2-ecdsa.md`, `results-phase2-environment.md`, `results-phase2-implementations.md`, `results-phase2-signer.md` | `archive/docs/` 같은 이름 |
| `docs/results-phase3-adaptive.md`, `-connections`, `-cores`, `-hedging`, `-load`, `-optimization`, `-repeat`, `-robustness`, `-scaling`, `-signer-transport` | `archive/docs/` 같은 이름 |

`SCRIPT.md`는 맨 위에 그대로 두었고 내용도 고치지 않았다. 그 안의 링크 `docs/legacy-script.md`는 `archive/docs/legacy-script.md`로 바꿔야 한다. 발표 자료나 질의응답 문서가 `docs/results-phase3-*.md`를 근거로 적고 있으면 `archive/docs/results-phase3-*.md`로 읽는다.

## 다른 브랜치의 커밋을 옮겨 오기

옛 구조에서 갈라진 브랜치(`forreal03/geo-placement`, `forreal03/sign-tuning`)의 이후 커밋은 `git merge`로 가져온다. git이 이름 바꾸기를 알아보므로 대부분 손댈 것이 없다. 이 저장소에서 시험한 결과다.

```sh
git merge forreal03/geo-placement
```

- **옮긴 파일을 고친 커밋.** 새 경로의 파일에 그대로 합쳐진다. 예: `harness/geo_campaign.py`의 수정은 `experiments/geo_campaign.py`에, `docs/results-phase3-load.md`의 수정은 `archive/docs/results-phase3-load.md`에 들어간다.
- **`docs/`, `results/geo/`에 새로 만든 파일.** 그 폴더는 옮기지 않았으므로 그대로 들어온다. `docs/appendix-method.md`도 그대로다.
- **`harness/` 바로 아래에 새로 만든 파일.** `harness/`의 파일이 여러 곳으로 나뉘었기 때문에, git은 가장 많은 파일이 간 `src/`를 제안하고 "CONFLICT (file location)"으로 멈춘다. 새 Python 스크립트라면 맞는 곳으로 옮긴 뒤 커밋한다.

  ```sh
  git mv src/new_tool.py experiments/new_tool.py   # 분석 스크립트면 analysis/
  git commit
  ```

- **`harness/internal/`, `harness/cmd/` 등에 새로 만든 파일.** git이 `src/internal/...`로 제안한다. 그 자리가 맞으므로 `git add`한 뒤 커밋한다.
- **새 커밋의 내용에 적힌 옛 경로.** 합친 뒤 남은 `harness/`를 찾아 위 표대로 고친다. 문서의 명령이 흔하다.

  ```sh
  git grep -n "harness/" -- ':!results' ':!archive/results'
  ```

  새 Go 파일이 옛 모듈 경로를 import하면 빌드가 실패한다. `.../quic-threshold-handshake/harness/`를 `.../quic-threshold-handshake/src/`로 바꾼다.

`git cherry-pick`으로 커밋 하나씩 옮겨도 같은 규칙이 적용된다.

## 측정 서버의 파일

`/mnt/data8tb/jypark/qth/` 아래의 빌드 결과(`bin/`, `bin-tuning/`), 키, 인증서, 측정 결과는 저장소 밖에 있어 바뀌지 않았다. `experiments/local/build.sh`는 전과 같이 `$QTH_ROOT/bin`에 빌드한다.
