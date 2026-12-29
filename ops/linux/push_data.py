#!/usr/bin/env python3
"""ops/linux/push_data.py -- send the day's compact data to the PRIVATE data repo.

nightly.py runs this last, and only when config/data_push.local.toml
(git-ignored) names the local clone of the data repo:

    repo = '/srv/altair-data'

The clone must have an empty .altair-data-repo file at its root. This script
refuses any other folder, and refuses a clone whose origin is the public ALTAIR repo.

WHAT GOES, for the one day: bars/<yyyy>/<day>.csv.gz, candles/<seg>/<inst>/<tf>/<day>.csv,
iv/<INDEX>/<day>.csv, vol/<yyyy>/<day>.csv.gz, chain_iv/<yyyy>/<day>.csv.gz,
depth/<yyyy>/<day>.csv.gz (five-level book per minute), flow/<yyyy>/<day>.csv.gz (aggressor
buy/sell volume per minute),
chain_snap/<day>/<HHMM>.csv.gz, fyers_chain/<day>/<name>.csv.gz (altair_fyers_chain's
FYERS option-chain history, open interest per minute from 2026-12-23), fyers_oi/ (FYERS history with
open interest fetched on 2026-12-22, each file once), the OI live tab's logs (research/oi/live/:
direction calls, trade ideas, each day's last view), reports/<day>/ (decode, snapshot manifest, conflicts,
run.json, forecast_curriculum.txt, leak_check.csv, vol_forecast.txt, train_all/), logs/altair-<day>.log,
recorded_days.csv (session_check.py: is each recorded day complete), the day's rows of the
paper ledger (paper/<yyyy>/<day>_trades.csv, _decisions.csv, _fills.csv; every trade with
why_in / why_out) and scoreboard/<day>.csv when the nightly wrote one.
WHAT NEVER GOES: tapes, anything else under data/live/ than the IV and the paper ledger's
day rows, and session
or credential files of any kind. Every file is checked again before the commit,
by name and by content.

It pushes with the server's own git login (a deploy key for the data repo only);
ALTAIR stores no token.

    ops/linux/push_data.py --day 2026-11-03 [--go]
"""

from __future__ import annotations

import argparse
import csv
import gzip
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from altair_ops import ROOT, log
from ops_alerts import clear_alert, raise_alert

NAME_FENCE = re.compile(r"(?i)session|secret|token|credential|\.env|api_key|password")
CONTENT_FENCE = re.compile(r'(?i)"?(access_token|refresh_token|client_secret|secret_key)"?\s*[:=]\s*"?[A-Za-z0-9._-]{12,}')


def repo_from_config(cfg: Path) -> str | None:
    for line in cfg.read_text().splitlines():
        m = re.match(r"""^\s*repo\s*=\s*['"](.+)['"]\s*$""", line)
        if m:
            return m.group(1)
    return None


def public_origin(origin: str) -> bool:
    return not origin or re.search(r"(?i)shah18122/altair(\.git)?$", origin) is not None


def _field(line: str, idx: int) -> str:
    """Field idx of a CSV line (quotes respected), '' if it has fewer."""
    try:
        row = next(csv.reader([line]))
    except (csv.Error, StopIteration):
        return ""
    return row[idx] if idx < len(row) else ""


def fyers_chain_files(store: Path, day: str) -> list[tuple[Path, str]]:
    """data/store/fyers_chain/<day>/*.csv -> fyers_chain/<day>/<name>.csv.gz in the data repo."""
    d = store / "fyers_chain" / day
    return [(f, f"fyers_chain/{day}/{f.name}.gz") for f in sorted(d.glob("*.csv"))] if d.is_dir() else []


def fyers_oi_files(store: Path, repo: Path) -> list[tuple[Path, str]]:
    """data/store/fyers_oi/ (a year of index futures and every option listed on 2026-12-22, one-minute bars
    with open interest) -> fyers_oi/<same path>.gz, the files the data repo does not have yet."""
    d = store / "fyers_oi"
    if not d.is_dir():
        return []
    out = [(f, f"fyers_oi/{f.relative_to(d).as_posix()}.gz") for f in sorted(d.rglob("*.csv"))]
    return [(f, rel) for f, rel in out if not (repo / rel).is_file()]


def git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", required=True)
    ap.add_argument("--go", action="store_true")
    a = ap.parse_args()
    day = a.day

    cfg = ROOT / "config" / "data_push.local.toml"
    if not cfg.is_file():
        log("push", "WARN", f"no {cfg}: nothing pushed")
        return 0
    r = repo_from_config(cfg)
    if not r:
        log("push", "ERROR", f"{cfg} has no repo = '...' line")
        return 2
    repo = Path(r)
    if not (repo / ".altair-data-repo").is_file():
        log("push", "ERROR", f"{repo} is not a data repo (no .altair-data-repo marker): nothing pushed")
        return 2
    origin = git(repo, "remote", "get-url", "origin").stdout.strip()
    if public_origin(origin):
        log("push", "ERROR", f"refusing to push: {repo}'s origin is '{origin}' (must be the private data repo)")
        return 2

    copied: list[str] = []

    def gz(src: Path, rel: str) -> None:
        dst = repo / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        with open(src, "rb") as i, gzip.open(dst, "wb", compresslevel=9) as o:
            shutil.copyfileobj(i, o)
        copied.append(rel)

    def plain(src: Path, rel: str) -> None:
        dst = repo / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        copied.append(rel)

    yyyy = day[:4]
    s = ROOT / "data" / "store"
    ticks = s / "ticks" / day
    for name, kind in (("bars_1m.csv", "bars"), ("vol_1m.csv", "vol"), ("chain_iv_1m.csv", "chain_iv"),
                       ("depth_1m.csv", "depth"), ("flow_1m.csv", "flow")):
        if (ticks / name).is_file():
            gz(ticks / name, f"{kind}/{yyyy}/{day}.csv.gz")
    snapdir = s / "chain_snap" / day
    if snapdir.is_dir():
        for f in sorted(snapdir.glob("*.csv")):
            gz(f, f"chain_snap/{day}/{f.name}.gz")
    for f, rel in fyers_chain_files(s, day) + fyers_oi_files(s, repo):
        gz(f, rel)
    if (ticks / "_decode.json").is_file():
        plain(ticks / "_decode.json", f"reports/{day}/decode.json")
    fy = s / "fyers"
    if fy.is_dir():
        for f in sorted(fy.rglob(f"{day}.csv")):
            plain(f, f"candles/{f.relative_to(fy).as_posix()}")
    iv = ROOT / "data" / "live" / "iv"
    if iv.is_dir():
        for f in sorted(iv.rglob(f"{day}.csv")):
            plain(f, f"iv/{f.parent.name}/{day}.csv")
    snap = s / "snapshots" / day
    if (snap / "_snapshot.json").is_file():
        plain(snap / "_snapshot.json", f"reports/{day}/snapshot.json")
    if (snap / "_conflicts.csv").is_file():
        gz(snap / "_conflicts.csv", f"reports/{day}/conflicts.csv.gz")
    for f in ("run.json", "forecast_curriculum.txt", "leak_check.csv", "vol_forecast.txt", "s1_verdict.json"):
        if (s / "runs" / day / f).is_file():
            plain(s / "runs" / day / f, f"reports/{day}/{f}")
    ta = s / "runs" / day / "train_all"
    if ta.is_dir():   # ops/linux/train_all.py: the summary and each job's printed result
        for f in sorted(list(ta.glob("summary.*")) + list(ta.glob("*.txt"))):
            if f.stat().st_size <= 2 * 2**20:
                plain(f, f"reports/{day}/train_all/{f.name}")
    rd = s / "recorded_days.csv"
    if rd.is_file():
        plain(rd, "recorded_days.csv")
    # The paper ledger's rows for the day (the files are cumulative on the server).
    paper = ROOT / "data" / "live" / "paper"
    for name, col in (("trades", "date"), ("decisions", "time"), ("fills", "time")):
        src = paper / f"{name}.csv"
        if not src.is_file():
            continue
        with open(src, newline="", errors="replace") as f:
            lines = f.read().splitlines()
        if not lines:
            continue
        head = lines[0].split(",")
        if col not in head:
            continue
        idx = head.index(col)
        keep = [ln for ln in lines[1:] if _field(ln, idx).startswith(day)]
        if keep:
            rel = f"paper/{yyyy}/{day}_{name}.csv"
            dst = repo / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text("\n".join([lines[0]] + keep) + "\n")
            copied.append(rel)
    sb = s / "runs" / day / "scoreboard.csv"
    if sb.is_file():
        plain(sb, f"scoreboard/{day}.csv")
    # OI live (ops/linux/oi_live.py), the only OI system: every direction call, scored, each day's
    # trade ideas with their result, and each day's last view. (The old nightly OI tab's findings.csv
    # and daily JSON, research/oi/daily/ in altair-data, stay there as history; nothing writes them
    # any more.)
    oi_dir = ROOT / "data" / "research" / "oi"
    lv = oi_dir / "live"
    for name in ("forecasts.csv", "trade_ideas.csv", "itm_orders.csv", "engine_history.csv"):
        if (lv / name).is_file():
            plain(lv / name, f"research/oi/live/{name}")
    for f in sorted(lv.glob("[0-9][0-9][0-9][0-9]/*.json")):
        plain(f, f"research/oi/live/daily/{f.parent.name}/{f.name}")
    lg = ROOT / "data" / "logs" / f"altair-{day}.log"
    if lg.is_file():
        plain(lg, f"logs/altair-{day}.log")

    if not copied:
        log("push", "WARN", f"nothing to push for {day}")
        return 0

    # The second fence: no credential by name or by content, whatever was copied.
    for rel in copied:
        if NAME_FENCE.search(rel):
            log("push", "ERROR", f"refusing to push: {rel} has a credential-like name")
            return 3
        p = repo / rel
        text = gzip.open(p, "rt", errors="replace").read() if rel.endswith(".gz") else p.read_text(errors="replace")
        if CONTENT_FENCE.search(text):
            p.unlink()
            log("push", "ERROR", f"refusing to push: {rel} contains a credential-like value (file removed from the data repo)")
            return 3

    if not a.go:
        print(f"DRY RUN: {len(copied)} file(s) copied into {repo}, nothing committed")
        return 0
    git(repo, "add", "--", *copied)
    if git(repo, "diff", "--cached", "--quiet").returncode != 0:
        git(repo, "commit", "-q", "-m", f"data {day}")
    git(repo, "fetch", "-q", "origin")
    ahead = git(repo, "rev-list", "--count", "@{u}..HEAD").stdout.strip()
    if ahead in ("", "0"):
        log("push", "INFO", f"data {day} already pushed: nothing new")
        clear_alert("push")
        return 0
    last = ""
    for wait in (0, 2, 4, 8, 16):
        time.sleep(wait)
        r = git(repo, "push", "-q", "origin", "HEAD")
        if r.returncode == 0:
            log("push", "INFO", f"pushed {len(copied)} file(s) for {day} ({ahead} commit(s)) to {origin}")
            clear_alert("push")
            return 0
        last = (r.stderr or "").strip().splitlines()[-1:] or [""]
        last = last[0]
        # Someone else (a research PR merged on GitHub) moved the data repo: put the
        # server's commits on top of it. Only data files are ever committed here, so
        # a rebase onto new research/ or merged/ files does not conflict.
        if "rejected" in (r.stderr or "") or "fetch first" in (r.stderr or "") or "non-fast-forward" in (r.stderr or ""):
            rb = git(repo, "pull", "-q", "--rebase")
            if rb.returncode != 0:
                git(repo, "rebase", "--abort")
                last = "rebase onto the remote failed: " + (rb.stderr or "").strip()[-200:]
    log("push", "ERROR", f"push for {day} failed after 5 tries: {last} (committed locally; the next push carries it)")
    raise_alert("push", f"altair-data push for {day} failed: {last[:200]}")
    return 4


if __name__ == "__main__":
    sys.exit(main())
