"""다른 사람이 서버를 쓰는지 본다. 측정 전에 기다리고, 측정 중에 방해를 센다.

이 서버는 여러 사람이 쓴다. 다른 프로세스가 CPU를 쓰면 연결 시간이 늘어난다.
이 모듈은 /proc을 1초마다 읽어 "남의 CPU 사용"을 구한다.

남의 CPU 사용 = 측정을 돌리는 프로세스의 자손이 아닌 모든 프로세스가 1초 동안 쓴 CPU 시간(코어 수).
SMT 형제 스레드(CPU c와 c+16)가 한 코어를 나눠 쓰므로 CPU 0~15만 보지 않고 32개 스레드 전체를 본다.
어느 CPU에서 돌았는지는 따지지 않는다. 고정하지 않은 프로세스는 어느 CPU로도 옮겨 가기 때문이다.

기준은 아래 상수다. docs/results-geo.md에 이유를 적었다.
"""

import os
import threading
import time
from dataclasses import dataclass, field

TICK = os.sysconf("SC_CLK_TCK")

# 아무도 방해하지 않을 때도 남의 CPU 사용은 0.12~0.41코어, 평균 0.27코어였다(2026-12-01, 30초).
# 다른 사용자의 터미널과 에이전트다. 기준은 그 평균의 두세 배로 잡았다.
# 측정을 시작하기 전: 남의 CPU 사용이 QUIET_CORES 미만인 초가 QUIET_SECONDS번 이어져야 한다.
QUIET_CORES = 0.6
QUIET_SECONDS = 5
# 측정 중: 연속한 WINDOW초의 평균이 DISTURB_CORES를 넘는 구간이 있으면 방해받았다고 본다.
WINDOW = 5
DISTURB_CORES = 0.8


def ancestors(pid: int) -> set[int]:
    """pid의 조상. 이 측정을 시킨 터미널과 에이전트는 남이 아니다."""
    out, processes = set(), read_processes()
    while pid in processes and pid > 1:
        pid = processes[pid][0]
        # init(1)을 넣으면 모든 프로세스가 자손이 되어 남의 CPU가 0으로 나온다.
        if pid > 1:
            out.add(pid)
    return out


def read_processes() -> dict[int, tuple[int, int, str]]:
    """pid -> (ppid, utime + stime(틱), 이름). 읽는 도중 사라진 프로세스는 뺀다."""
    out = {}
    for name in os.listdir("/proc"):
        if not name.isdigit():
            continue
        try:
            with open(f"/proc/{name}/stat") as f:
                text = f.read()
        except OSError:
            continue
        # 이름에 공백과 괄호가 들어갈 수 있어 마지막 ')' 뒤를 읽는다.
        head, _, tail = text.rpartition(")")
        fields = tail.split()
        comm = head.partition("(")[2]
        out[int(name)] = (int(fields[1]), int(fields[11]) + int(fields[12]), comm)
    return out


def descendants(processes: dict[int, tuple[int, int, str]], roots: set[int]) -> set[int]:
    """roots와 그 자손. 부모를 따라 올라가며 확인한다."""
    mine = set(roots)
    for pid in processes:
        chain, cur = [], pid
        while cur in processes and cur not in mine and cur > 1:
            chain.append(cur)
            cur = processes[cur][0]
        if cur in mine:
            mine.update(chain)
    return mine


def qth_container_ids() -> list[str]:
    """이 측정이 띄운 컨테이너(이름이 qth-로 시작)의 id. docker 실행기에서 쓴다.
    컨테이너 안의 프로세스는 우리 프로세스의 자손이 아니라서, 이렇게 따로 알아내 "남"에서 뺀다.
    다른 사람의 컨테이너는 이름이 달라 그대로 남으로 센다."""
    import subprocess
    try:
        out = subprocess.run(["sg", "docker", "-c", "docker ps --no-trunc --filter name=qth- --format {{.ID}}"],
                             capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return out.split()


def container_pids(ids: list[str]) -> set[int]:
    """cgroup 경로에 컨테이너 id가 든 프로세스."""
    if not ids:
        return set()
    found = set()
    for name in os.listdir("/proc"):
        if not name.isdigit():
            continue
        try:
            with open(f"/proc/{name}/cgroup") as f:
                text = f.read()
        except OSError:
            continue
        if any(i in text for i in ids):
            found.add(int(name))
    return found


def others_cores(before, after, roots: set[int], extra: set[int] | frozenset = frozenset()) -> tuple[float, str]:
    """두 표본 사이에 남이 쓴 CPU(코어 수)와 가장 많이 쓴 프로세스 이름. extra는 우리 것으로 치는 pid다."""
    mine = descendants(after, roots) | set(extra)
    total, top = 0, ("", 0)
    for pid, (_, ticks, comm) in after.items():
        if pid in mine or pid not in before:
            continue
        used = ticks - before[pid][1]
        total += max(used, 0)
        if used > top[1]:
            top = (comm, used)
    return total / TICK, top[0]


@dataclass
class Report:
    seconds: int = 0
    mean_cores: float = 0.0
    max_cores: float = 0.0
    worst_window: float = 0.0
    disturbed: bool = False
    top: str = ""
    series: list[float] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"seconds": self.seconds, "others_mean_cores": round(self.mean_cores, 3),
                "others_max_cores": round(self.max_cores, 3), "others_worst_window_cores": round(self.worst_window, 3),
                "disturbed": self.disturbed, "top_process": self.top, "window_s": WINDOW, "threshold_cores": DISTURB_CORES}


def judge(series: list[float]) -> tuple[float, bool]:
    """연속한 WINDOW초 평균의 최댓값과 방해 여부. 측정이 WINDOW초보다 짧으면 전체 평균으로 본다."""
    if not series:
        return 0.0, False
    if len(series) < WINDOW:
        mean = sum(series) / len(series)
        return mean, mean > DISTURB_CORES
    worst = max(sum(series[i:i + WINDOW]) / WINDOW for i in range(len(series) - WINDOW + 1))
    return worst, worst > DISTURB_CORES


class Monitor:
    """측정을 도는 동안 1초마다 남의 CPU 사용을 적는다. roots는 측정 프로세스의 pid다."""

    def __init__(self, roots: set[int], container_ids=None):
        """container_ids는 이 측정의 컨테이너 id 목록을 돌려주는 함수다(docker 실행기)."""
        self.container_ids = container_ids
        self.roots = roots | {os.getpid()} | ancestors(os.getpid())
        self.series: list[float] = []
        self.tops: list[str] = []
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        before = read_processes()
        while not self._stop.wait(1.0):
            after = read_processes()
            extra = container_pids(self.container_ids()) if self.container_ids else frozenset()
            used, top = others_cores(before, after, self.roots, extra)
            self.series.append(used)
            self.tops.append(top)
            before = after

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        self._thread.join()

    def report(self) -> Report:
        worst, disturbed = judge(self.series)
        rep = Report(seconds=len(self.series), worst_window=worst, disturbed=disturbed, series=list(self.series))
        if self.series:
            rep.mean_cores = sum(self.series) / len(self.series)
            rep.max_cores = max(self.series)
            i = self.series.index(rep.max_cores)
            rep.top = self.tops[i]
        return rep


def wait_quiet(log=print, max_wait_s: float = 6 * 3600, container_ids=None) -> float:
    """남의 CPU 사용이 QUIET_CORES 미만인 초가 QUIET_SECONDS번 이어질 때까지 기다린다. 기다린 초를 돌려준다."""
    roots = {os.getpid()} | ancestors(os.getpid())
    started, quiet = time.monotonic(), 0
    before = read_processes()
    last_log = started
    while quiet < QUIET_SECONDS:
        time.sleep(1.0)
        after = read_processes()
        extra = container_pids(container_ids()) if container_ids else frozenset()
        used, top = others_cores(before, after, roots, extra)
        before = after
        quiet = quiet + 1 if used < QUIET_CORES else 0
        waited = time.monotonic() - started
        if quiet == 0 and time.monotonic() - last_log > 300:
            log(f"# 서버가 한가하지 않다. 기다리는 중 ({waited:.0f}초, 남의 CPU {used:.2f}코어, {top})")
            last_log = time.monotonic()
        if waited > max_wait_s:
            log(f"# {max_wait_s:.0f}초를 기다렸지만 한가해지지 않았다. 그대로 시작한다")
            break
    return time.monotonic() - started - QUIET_SECONDS
