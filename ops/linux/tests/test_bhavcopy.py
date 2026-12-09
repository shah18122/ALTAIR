"""Tests for ops/linux/bhavcopy.py: both NSE file formats parse into the same columns."""

from __future__ import annotations

import datetime as dt
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import bhavcopy  # noqa: E402

OLD = ("INSTRUMENT,SYMBOL,EXPIRY_DT,STRIKE_PR,OPTION_TYP,OPEN,HIGH,LOW,CLOSE,SETTLE_PR,CONTRACTS,VAL_INLAKH,OPEN_INT,CHG_IN_OI,TIMESTAMP,\n"
       "FUTIDX,BANKNIFTY,28-Dec-2023,0,XX,47050.05,47599,46961.3,47499.8,47499.8,182335,1292038.16,2030655,107865,08-DEC-2023,\n"
       "OPTIDX,NIFTY,14-Dec-2023,21000,CE,10,12,9,11,11,500,1,1000,50,08-DEC-2023,\n"
       "FUTCUR,USDINR,28-Dec-2023,0,XX,1,1,1,1,1,1,1,1,1,08-DEC-2023,\n")
NEW = ("TradDt,BizDt,Sgmt,Src,FinInstrmTp,FinInstrmId,ISIN,TckrSymb,SctySrs,XpryDt,FininstrmActlXpryDt,StrkPric,OptnTp,"
       "FinInstrmNm,OpnPric,HghPric,LwPric,ClsPric,LastPric,PrvsClsgPric,UndrlygPric,SttlmPric,OpnIntrst,ChngInOpnIntrst,"
       "TtlTradgVol,TtlTrfVal,TtlNbOfTxsExctd,SsnId,NewBrdLotQty,Rmks,Rsvd1,Rsvd2,Rsvd3,Rsvd4\n"
       "2026-12-08,2026-12-08,FO,NSE,IDO,53619,,NIFTY,,2027-12-28,2027-12-28,23000.00,PE,NIFTY27DEC23000PE,306.75,306.75,"
       "280.30,295.95,298.00,302.75,25935.35,295.95,468980,1875,357,540457742.50,285,F1,65,,,,,\n")


def zipped(text: str, name: str, d: Path) -> Path:
    p = d / (name + ".zip")
    with zipfile.ZipFile(p, "w") as z:
        z.writestr(name, text)
    return p


class BhavTest(unittest.TestCase):
    def test_urls(self):
        self.assertIn("/historical/DERIVATIVES/2023/DEC/fo08DEC2023", bhavcopy.url_and_name(dt.date(2023, 12, 8))[0])
        self.assertIn("_0_0_0_20261208_F_0000", bhavcopy.url_and_name(dt.date(2026, 12, 8))[0])

    def test_both_formats(self):
        with tempfile.TemporaryDirectory() as t:
            old = list(bhavcopy.rows_of(zipped(OLD, "fo08DEC2023bhav.csv", Path(t)), dt.date(2023, 12, 8)))
            new = list(bhavcopy.rows_of(zipped(NEW, "x.csv", Path(t)), dt.date(2026, 12, 8)))
        self.assertEqual(len(old), 2)                       # currency futures dropped
        self.assertEqual(old[0][1:6], ("FUTIDX", "BANKNIFTY", "2023-12-28", 0.0, "XX"))
        self.assertEqual(old[1][12], "1000")                # OI
        self.assertEqual(new[0][1:6], ("OPTIDX", "NIFTY", "2027-12-28", 23000.0, "PE"))
        self.assertEqual(new[0][12], "468980")
        self.assertEqual(len(new[0]), len(bhavcopy.COLS))


if __name__ == "__main__":
    unittest.main()
