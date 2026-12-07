"""ops/linux/ops_alerts.py -- loud, same-day alerts for the things that must not fail silently.

A raised alert goes to three places at once:
  * data/live/ops_alerts.json  {"alerts": {key: {"since": iso, "text": str}}}, which the
    desktop's start page shows in red until the alert is cleared;
  * the day's log (data/logs/altair-<day>.log) as an ERROR line;
  * the journal (stderr), so `journalctl -p err` shows it.

Keys in use: "feed" (record_session.py: the feed streams nothing during market hours,
or FYERS refused the subscription) and "push" (push_data.py: the day's data did not
reach altair-data). Clearing a key removes it once the condition is gone.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
from pathlib import Path

from altair_ops import ROOT, log

PATH = ROOT / "data" / "live" / "ops_alerts.json"


def _read() -> dict:
    try:
        d = json.loads(PATH.read_text())
        return d if isinstance(d.get("alerts"), dict) else {"alerts": {}}
    except (OSError, ValueError):
        return {"alerts": {}}


def _write(d: dict) -> None:
    PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(d, indent=2) + "\n")
    os.replace(tmp, PATH)


def raise_alert(key: str, text: str) -> None:
    d = _read()
    old = d["alerts"].get(key)
    since = old["since"] if old else dt.datetime.now().astimezone().isoformat(timespec="seconds")
    d["alerts"][key] = {"since": since, "text": text}
    _write(d)
    log("alert", "ERROR", f"{key}: {text}")
    print(f"ALTAIR ALERT {key}: {text}", file=sys.stderr, flush=True)


def clear_alert(key: str) -> None:
    d = _read()
    if key in d["alerts"]:
        del d["alerts"][key]
        _write(d)
        log("alert", "INFO", f"{key}: cleared")


def active() -> dict:
    return _read()["alerts"]
