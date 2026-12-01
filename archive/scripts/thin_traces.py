#!/usr/bin/env python3
"""Thins the per-request records of fixed-rate cells so that a campaign fits
in the repository.

usage: thin_traces.py RUN_DIR [RUN_DIR ...]

In every cell whose meta.json has a rate, each record file keeps evenly
spaced records and its last one: at most COORDINATOR_RECORDS of a
coordinator's sign-N.jsonl, and at most FRONT_RECORDS of client.jsonl and
server-trace.jsonl. Records of failed requests are thinned like the others;
meta.json holds their number. Warm-up records are all kept. Burst cells are
left whole.

meta.json, verdict.json and the summary files are not touched: the sustained
verdict, the failure count and the generator lag were computed from all
records on the measurement host. Percentiles computed afterwards come from
the records kept. A file that is already within its limit is left alone, so
the script can be run again.
"""

import argparse
import json
from pathlib import Path

COORDINATOR_RECORDS = 100
FRONT_RECORDS = 1000


def thin(path: Path, limit: int) -> None:
    lines = [line for line in path.read_text().splitlines() if line]
    special = {i for i, line in enumerate(lines) if '"warmup":true' in line}
    plain = [i for i in range(len(lines)) if i not in special]
    if len(plain) <= limit:
        return
    stride = -(-len(plain) // limit)
    keep = special | set(plain[::stride]) | {plain[-1]}
    path.write_text("".join(lines[i] + "\n" for i in sorted(keep)))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("runs", nargs="+", type=Path)
    args = parser.parse_args()
    for run in args.runs:
        for meta in sorted(run.glob("*/*/meta.json")):
            if "rate" not in json.loads(meta.read_text()):
                continue
            for path in sorted(meta.parent.glob("*.jsonl")):
                thin(path, COORDINATOR_RECORDS if path.name.startswith("sign-") else FRONT_RECORDS)


if __name__ == "__main__":
    main()
