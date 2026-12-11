#!/usr/bin/env python3
"""ops/linux/ch_backup.py -- back the ClickHouse library up to the private altair-data repo, and restore it.

If the server dies, everything comes back from GitHub:

    ops/linux/ch_backup.py backup --go          # daily: a full backup on the 1st run of a month
                                                # (or with --full), else an incremental on top of it
    ops/linux/ch_backup.py restore --go         # fresh box: download the latest chain, RESTORE it
    ops/linux/ch_backup.py restore --into altair_restore_test --go   # test: restore beside the live DB
    ops/linux/ch_backup.py list                 # what is on GitHub (MANIFEST.csv)

How:
  * ClickHouse `BACKUP DATABASE altair TO File(...)` (zip, zstd parts) into /srv/altair-chbackup
    (ops/clickhouse/altair.xml allows that path). Incrementals use `base_backup` = the month's full.
  * The archive is cut into parts under 1.9 GB and uploaded as assets of a GitHub release
    `ch-<stamp>` on shah18122/altair-data (private). Token: /etc/altair/github_backup.token
    (fine-grained, altair-data only, Contents: read and write). Never logged, never in git.
  * clickhouse/MANIFEST.csv (stamp, kind, base, parts, sha256, bytes), clickhouse/ddl.sql and
    clickhouse/rows.csv (rows per table) are committed to altair-data the normal way.
  * Restore downloads the full and every incremental after it, checks sha256, joins the parts
    and runs RESTORE (base_backup chain) into the target database.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from altair_ops import ist_now, log  # noqa: E402
from tsdb import DB, ClickHouse, in_market_hours, quote  # noqa: E402

REPO = "shah18122/altair-data"
DATA = Path("/srv/altair-data")
BDIR = Path("/srv/altair-chbackup")          # ClickHouse writes here (allowed_path)
TOKEN_FILE = Path("/etc/altair/github_backup.token")
PART = 1900 * 1024 * 1024
MANIFEST = DATA / "clickhouse" / "MANIFEST.csv"
MCOLS = ["stamp", "kind", "base", "file", "bytes", "sha256", "parts", "tag"]


def token() -> str:
    t = os.environ.get("ALTAIR_GITHUB_TOKEN", "")
    if not t and TOKEN_FILE.is_file():
        t = TOKEN_FILE.read_text().strip()
    if not t:
        raise RuntimeError(f"no GitHub token: put a fine-grained token (altair-data, Contents read/write) in {TOKEN_FILE}")
    return t


def gh(method: str, url: str, data: bytes | None = None, ctype: str = "application/json", raw: bool = False):
    if not url.startswith("http"):
        url = f"https://api.github.com/repos/{REPO}{url}"
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Bearer {token()}", "Accept": "application/octet-stream" if raw else "application/vnd.github+json",
        "Content-Type": ctype, "User-Agent": "altair-backup", "X-GitHub-Api-Version": "2022-11-28"})
    with urllib.request.urlopen(req, timeout=3600) as r:
        body = r.read()
    return body if raw else (json.loads(body) if body else {})


def read_manifest() -> list[dict]:
    if not MANIFEST.is_file():
        return []
    with open(MANIFEST, newline="") as f:
        return list(csv.DictReader(f))


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(8 << 20), b""):
            h.update(b)
    return h.hexdigest()


def git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(DATA), *args], capture_output=True, text=True)


def backup(ch: ClickHouse, full: bool) -> int:
    rows = read_manifest()
    fulls = [r for r in rows if r["kind"] == "full"]
    stamp = ist_now().strftime("%Y%m%d-%H%M")
    month = stamp[:6]
    if not fulls or full or fulls[-1]["stamp"][:6] != month:
        kind, base = "full", ""
    else:
        kind, base = "incr", fulls[-1]["file"]
        if not (BDIR / base).is_file():
            log("chbackup", "WARN", f"base {base} is not on this box: taking a full backup instead")
            kind, base = "full", ""
    name = f"altair-{kind}-{stamp}.zip"
    settings = f" SETTINGS base_backup = File({quote(str(BDIR / base))})" if base else ""
    # Scratch tables are not part of the library.
    ch.q(f"DROP TABLE IF EXISTS {DB}.tl_work")
    ch.q(f"BACKUP DATABASE {DB} TO File({quote(str(BDIR / name))}){settings}")
    arc = BDIR / name
    size, digest = arc.stat().st_size, sha256(arc)
    tag = f"ch-{stamp}"
    rel = gh("POST", "/releases", json.dumps({"tag_name": tag, "name": f"ClickHouse {kind} {stamp}",
                                              "body": f"ClickHouse library backup ({kind}{', base ' + base if base else ''}).",
                                              "draft": False, "prerelease": False}).encode())
    upload = rel["upload_url"].split("{")[0]
    nparts = 0
    with open(arc, "rb") as f:
        while True:
            chunk = f.read(PART)
            if not chunk:
                break
            pname = f"{name}.part{nparts:03d}"
            gh("POST", f"{upload}?name={urllib.parse.quote(pname)}", chunk, "application/octet-stream")
            nparts += 1
    # The record, the schema and the row counts go to altair-data as ordinary files.
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    rows.append({"stamp": stamp, "kind": kind, "base": base, "file": name, "bytes": str(size), "sha256": digest,
                 "parts": str(nparts), "tag": tag})
    with open(MANIFEST, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=MCOLS)
        w.writeheader()
        w.writerows(rows)
    tables = ch.q(f"SELECT name FROM system.tables WHERE database = {quote(DB)} ORDER BY name").split()
    (MANIFEST.parent / "ddl.sql").write_text(
        "\n\n".join(ch.q(f"SHOW CREATE TABLE {DB}.`{t}` FORMAT TSVRaw").strip() + ";" for t in tables) + "\n")
    (MANIFEST.parent / "rows.csv").write_text(ch.q(
        f"SELECT table, sum(rows) AS rows, sum(bytes_on_disk) AS bytes, min(min_date) AS first, max(max_date) AS last "
        f"FROM system.parts WHERE database = {quote(DB)} AND active GROUP BY table ORDER BY table FORMAT CSVWithNames"))
    git("add", "clickhouse")
    git("commit", "-q", "-m", f"clickhouse: {kind} backup {stamp} ({size / 2**30:.2f} GB, release {tag})")
    p = git("push", "-q")
    if p.returncode != 0:
        git("pull", "--rebase", "-q")
        p = git("push", "-q")
    # Keep this month's full and its incrementals on the box; older archives are on GitHub.
    keep = {name, base}
    for old in BDIR.glob("altair-*.zip"):
        if old.name not in keep and (kind == "full" or old.name.startswith("altair-incr-")) and old.name != name:
            if kind == "full" or old.stat().st_mtime < arc.stat().st_mtime - 86400:
                old.unlink(missing_ok=True)
    log("chbackup", "INFO", f"{kind} backup {name}: {size / 2**30:.2f} GB in {nparts} part(s) -> release {tag}"
                            f"{'' if p.returncode == 0 else ' (manifest push FAILED: ' + p.stderr.strip()[:200] + ')'}")
    return 0 if p.returncode == 0 else 1


def fetch(row: dict) -> Path:
    dst = BDIR / row["file"]
    if dst.is_file() and dst.stat().st_size == int(row["bytes"]) and sha256(dst) == row["sha256"]:
        return dst
    rel = gh("GET", f"/releases/tags/{row['tag']}")
    assets = sorted((a for a in rel["assets"] if a["name"].startswith(row["file"] + ".part")), key=lambda a: a["name"])
    tmp = dst.with_suffix(".download")
    with open(tmp, "wb") as f:
        for a in assets:
            f.write(gh("GET", a["url"], raw=True))
    if sha256(tmp) != row["sha256"]:
        raise RuntimeError(f"{row['file']}: sha256 mismatch after download")
    tmp.replace(dst)
    return dst


def restore(ch: ClickHouse, into: str) -> int:
    rows = read_manifest()
    if not rows:
        raise RuntimeError(f"no {MANIFEST} (git pull /srv/altair-data first)")
    last = rows[-1]
    chain = [last] if last["kind"] == "full" else [r for r in rows if r["file"] == last["base"]] + [last]
    for r in chain:
        fetch(r)
    ch.q(f"DROP DATABASE IF EXISTS `{into}`") if into != DB else None
    ch.q(f"RESTORE DATABASE {DB} AS `{into}` FROM File({quote(str(BDIR / last['file']))})")
    n = ch.q(f"SELECT sum(rows) FROM system.parts WHERE database = {quote(into)} AND active").strip()
    log("chbackup", "INFO", f"restored {last['file']} ({last['kind']}) into {into}: {n} rows")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("job", choices=("backup", "restore", "list"))
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--into", default=DB, help="database to restore into (default altair)")
    ap.add_argument("--go", action="store_true")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    if a.job == "list":
        for r in read_manifest():
            print(r["stamp"], r["kind"], f"{int(r['bytes']) / 2**30:.2f} GB", r["parts"], "part(s)", r["tag"])
        return 0
    if not a.go:
        print(f"would {a.job} (--go)")
        return 0
    if in_market_hours(ist_now()) and not a.force:
        print("market hours: not now")
        return 0
    if a.job == "backup" and not (os.environ.get("ALTAIR_GITHUB_TOKEN") or TOKEN_FILE.is_file()):
        log("chbackup", "WARN", f"no {TOKEN_FILE}: ClickHouse backup skipped (nothing else changes)")
        return 0
    ch = ClickHouse()
    try:
        return backup(ch, a.full) if a.job == "backup" else restore(ch, a.into)
    except (RuntimeError, OSError, urllib.error.URLError, KeyError) as e:
        log("chbackup", "ERROR", str(e))
        return 1


if __name__ == "__main__":
    sys.exit(main())
