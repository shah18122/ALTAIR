# Event study: the move after each OI condition

Pre-registration: research/oi/HYPOTHESES_EVENTS.md (committed before this run). Code: research/oi/study_events.py.
Run 2026-12-17 16:33 IST; events 2019-02-01 .. 2026-12-16. Move = next open to close of day t+h (h = 1, 3, 5 sessions).

**Direction: 0 of 198 event x horizon tests real** (same sign dev and holdout, Holm p < 0.05).

**Size: 0 of 198 real** (bigger or smaller moves than VIX and recent volatility say).

## 1 session after (next open to close of t+1)

Mean move and |move| in bp on event days, all years; Up = share of event days the index rose; Size = |move| relative to VIX vs other days (1.00 = same); b and t: holdout effect (direction bp / log size).

| Event | Index | Days | Mean | Other days | Up | Mean abs | Size | Dir b hold (t) | Size b hold (t) |
|---|---|---|---|---|---|---|---|---|---|
| Fut long build-up | BANKNIFTY | 367 | -7 | -4 | 46% | 76 | 0.93 | -16 (-2.1) | -0.04 (-0.4) |
| Fut short build-up | BANKNIFTY | 361 | -6 | -4 | 47% | 95 | 1.09 | +14 (+1.9) | -0.01 (-0.1) |
| Fut short covering | BANKNIFTY | 641 | -3 | -5 | 45% | 75 | 0.95 | -1 (-0.3) | -0.09 (-1.2) |
| Fut long unwinding | BANKNIFTY | 564 | -3 | -5 | 51% | 79 | 1.05 | +3 (+0.6) | +0.15 (+1.8) |
| FII fut long ratio up | BANKNIFTY | 982 | -1 | -8 | 49% | 77 | 0.90 | -11 (-2.1) | -0.15 (-2.0) |
| FII fut long ratio down | BANKNIFTY | 955 | -8 | -1 | 46% | 83 | 1.11 | +11 (+2.1) | +0.15 (+2.0) |
| FII fut ratio above 60d median | BANKNIFTY | 936 | -2 | -7 | 48% | 82 | 0.98 | +2 (+0.4) | +0.02 (+0.3) |
| FII fut ratio below 60d median | BANKNIFTY | 985 | -7 | -2 | 46% | 79 | 1.02 | -2 (-0.4) | -0.02 (-0.3) |
| Client fut ratio down | BANKNIFTY | 963 | +2 | -11 | 51% | 80 | 1.01 | +2 (+0.5) | +0.04 (+0.6) |
| Client fut ratio up | BANKNIFTY | 974 | -11 | +2 | 44% | 80 | 0.99 | -2 (-0.5) | -0.04 (-0.6) |
| FII option net up | BANKNIFTY | 943 | -3 | -5 | 47% | 77 | 0.91 | -5 (-1.0) | -0.11 (-1.5) |
| FII option net down | BANKNIFTY | 994 | -5 | -3 | 48% | 83 | 1.10 | +5 (+1.0) | +0.11 (+1.5) |
| Pro fut net up | BANKNIFTY | 979 | -5 | -4 | 48% | 79 | 0.99 | +7 (+1.3) | +0.11 (+1.4) |
| Pro fut net down | BANKNIFTY | 958 | -4 | -5 | 47% | 81 | 1.01 | -7 (-1.3) | -0.11 (-1.4) |
| PCR up | BANKNIFTY | 899 | -1 | -8 | 46% | 77 | 0.95 | -8 (-1.5) | -0.09 (-1.2) |
| PCR down | BANKNIFTY | 1036 | -8 | -1 | 49% | 82 | 1.05 | +8 (+1.5) | +0.09 (+1.2) |
| PCR above 60d median | BANKNIFTY | 972 | -2 | -7 | 47% | 72 | 0.89 | +6 (+1.2) | -0.15 (-2.0) |
| PCR below 60d median | BANKNIFTY | 949 | -7 | -2 | 48% | 89 | 1.13 | -6 (-1.2) | +0.15 (+2.0) |
| Max pain above spot | BANKNIFTY | 982 | -4 | -5 | 49% | 87 | 1.12 | +6 (+1.2) | +0.07 (+1.0) |
| Max pain below spot | BANKNIFTY | 955 | -5 | -4 | 46% | 73 | 0.89 | -6 (-1.2) | -0.07 (-1.0) |
| Spot below wall midpoint | BANKNIFTY | 1138 | -4 | -5 | 48% | 84 | 1.16 | +2 (+0.4) | +0.07 (+0.9) |
| Spot above wall midpoint | BANKNIFTY | 799 | -5 | -4 | 47% | 75 | 0.87 | -2 (-0.4) | -0.07 (-0.9) |
| Trapped call writers dominate | BANKNIFTY | 1081 | -4 | -5 | 47% | 72 | 0.88 | -7 (-1.3) | -0.12 (-1.6) |
| Trapped put writers dominate | BANKNIFTY | 856 | -5 | -4 | 48% | 90 | 1.13 | +7 (+1.3) | +0.12 (+1.6) |
| Trapped fut shorts dominate | BANKNIFTY | 1087 | -4 | -5 | 46% | 71 | 0.87 | -3 (-0.7) | -0.07 (-0.8) |
| Trapped fut longs dominate | BANKNIFTY | 848 | -5 | -4 | 50% | 92 | 1.15 | +3 (+0.7) | +0.07 (+0.8) |
| Abnormal option churn | BANKNIFTY | 158 | -9 | -4 | 52% | 79 | 0.96 | +21 (+2.1) | -0.05 (-0.3) |
| Abnormal intraday share | BANKNIFTY | 80 | -4 | -5 | 45% | 86 | 0.87 | +14 (+1.0) | -0.20 (-0.9) |
| Abnormal FII fut change | BANKNIFTY | 121 | -9 | -4 | 52% | 106 | 1.07 | +5 (+0.3) | +0.20 (+1.2) |
| Abnormal FII hedging | BANKNIFTY | 141 | -3 | -6 | 44% | 84 | 0.96 | -8 (-0.9) | +0.06 (+0.5) |
| Abnormal fresh OI | BANKNIFTY | 127 | -15 | -4 | 49% | 75 | 0.92 | -4 (-0.3) | +0.09 (+0.6) |
| Abnormal straddle pairs | BANKNIFTY | 102 | +6 | -5 | 50% | 75 | 0.88 | +13 (+1.1) | -0.14 (-0.7) |
| Any abnormal flag | BANKNIFTY | 572 | -9 | -3 | 47% | 83 | 0.93 | +2 (+0.4) | -0.02 (-0.3) |
| Fut long build-up | NIFTY | 373 | -9 | -5 | 45% | 53 | 0.91 | -18 (-3.2) | +0.03 (+0.4) |
| Fut short build-up | NIFTY | 342 | -6 | -6 | 49% | 62 | 1.10 | +6 (+1.1) | +0.08 (+0.9) |
| Fut short covering | NIFTY | 654 | -3 | -7 | 50% | 54 | 0.89 | +2 (+0.5) | -0.06 (-0.8) |
| Fut long unwinding | NIFTY | 566 | -7 | -5 | 47% | 67 | 1.14 | +5 (+1.0) | -0.02 (-0.2) |
| FII fut long ratio up | NIFTY | 983 | -3 | -9 | 50% | 56 | 0.89 | -7 (-1.7) | -0.12 (-1.7) |
| FII fut long ratio down | NIFTY | 954 | -9 | -3 | 46% | 62 | 1.13 | +7 (+1.7) | +0.12 (+1.7) |
| FII fut ratio above 60d median | NIFTY | 936 | -3 | -9 | 49% | 57 | 0.88 | +2 (+0.6) | -0.02 (-0.2) |
| FII fut ratio below 60d median | NIFTY | 985 | -9 | -3 | 47% | 61 | 1.13 | -2 (-0.6) | +0.02 (+0.2) |
| Client fut ratio down | NIFTY | 964 | -3 | -9 | 49% | 57 | 0.95 | -0 (-0.0) | -0.06 (-0.8) |
| Client fut ratio up | NIFTY | 973 | -9 | -3 | 47% | 60 | 1.05 | +0 (+0.0) | +0.06 (+0.8) |
| FII option net up | NIFTY | 943 | -5 | -7 | 48% | 57 | 0.98 | -4 (-0.8) | +0.09 (+1.3) |
| FII option net down | NIFTY | 994 | -7 | -5 | 48% | 61 | 1.02 | +4 (+0.8) | -0.09 (-1.3) |
| Pro fut net up | NIFTY | 980 | -5 | -6 | 47% | 59 | 1.08 | +6 (+1.3) | +0.14 (+1.9) |
| Pro fut net down | NIFTY | 957 | -6 | -5 | 49% | 59 | 0.93 | -6 (-1.3) | -0.14 (-1.9) |
| PCR up | NIFTY | 891 | -7 | -5 | 47% | 58 | 0.97 | -7 (-1.6) | +0.03 (+0.5) |
| PCR down | NIFTY | 1045 | -5 | -7 | 49% | 60 | 1.03 | +7 (+1.6) | -0.03 (-0.5) |
| PCR above 60d median | NIFTY | 969 | -5 | -7 | 47% | 54 | 0.90 | +2 (+0.4) | -0.05 (-0.7) |
| PCR below 60d median | NIFTY | 952 | -7 | -5 | 49% | 64 | 1.11 | -2 (-0.4) | +0.05 (+0.7) |
| Max pain above spot | NIFTY | 867 | -2 | -9 | 51% | 67 | 1.20 | +6 (+1.5) | +0.05 (+0.6) |
| Max pain below spot | NIFTY | 1070 | -9 | -2 | 46% | 52 | 0.83 | -6 (-1.5) | -0.05 (-0.6) |
| Spot below wall midpoint | NIFTY | 1050 | -6 | -6 | 47% | 62 | 1.10 | -1 (-0.3) | +0.04 (+0.5) |
| Spot above wall midpoint | NIFTY | 887 | -6 | -6 | 49% | 56 | 0.91 | +1 (+0.3) | -0.04 (-0.5) |
| Trapped call writers dominate | NIFTY | 1128 | -7 | -4 | 47% | 51 | 0.79 | -2 (-0.6) | -0.16 (-2.1) |
| Trapped put writers dominate | NIFTY | 808 | -4 | -7 | 49% | 70 | 1.27 | +2 (+0.6) | +0.16 (+2.1) |
| Trapped fut shorts dominate | NIFTY | 1149 | -7 | -5 | 47% | 51 | 0.79 | -1 (-0.2) | -0.16 (-2.2) |
| Trapped fut longs dominate | NIFTY | 788 | -5 | -7 | 49% | 71 | 1.27 | +1 (+0.2) | +0.16 (+2.2) |
| Abnormal option churn | NIFTY | 158 | -16 | -5 | 47% | 63 | 1.02 | +14 (+1.7) | +0.15 (+1.1) |
| Abnormal intraday share | NIFTY | 79 | -10 | -6 | 53% | 60 | 0.93 | +1 (+0.1) | +0.01 (+0.0) |
| Abnormal FII fut change | NIFTY | 121 | -11 | -6 | 53% | 84 | 1.22 | +9 (+0.8) | +0.29 (+2.2) |
| Abnormal FII hedging | NIFTY | 141 | -12 | -6 | 46% | 60 | 1.07 | -9 (-1.2) | -0.08 (-0.5) |
| Abnormal fresh OI | NIFTY | 138 | -15 | -5 | 45% | 53 | 0.87 | +4 (+0.5) | -0.03 (-0.2) |
| Abnormal straddle pairs | NIFTY | 81 | -3 | -6 | 48% | 59 | 1.18 | +19 (+1.9) | +0.19 (+1.2) |
| Any abnormal flag | NIFTY | 574 | -10 | -4 | 49% | 62 | 1.01 | +6 (+1.3) | +0.09 (+1.1) |

## 3 sessions after (next open to close of t+3)

Mean move and |move| in bp on event days, all years; Up = share of event days the index rose; Size = |move| relative to VIX vs other days (1.00 = same); b and t: holdout effect (direction bp / log size).

| Event | Index | Days | Mean | Other days | Up | Mean abs | Size | Dir b hold (t) | Size b hold (t) |
|---|---|---|---|---|---|---|---|---|---|
| Fut long build-up | BANKNIFTY | 367 | +1 | +5 | 50% | 159 | 1.04 | -25 (-1.8) | +0.07 (+0.7) |
| Fut short build-up | BANKNIFTY | 361 | -4 | +6 | 54% | 182 | 1.15 | -6 (-0.5) | +0.05 (+0.5) |
| Fut short covering | BANKNIFTY | 640 | +3 | +4 | 52% | 156 | 0.91 | +5 (+0.5) | +0.02 (+0.2) |
| Fut long unwinding | BANKNIFTY | 562 | +12 | +0 | 55% | 150 | 0.98 | +16 (+1.5) | -0.10 (-1.2) |
| FII fut long ratio up | BANKNIFTY | 982 | +11 | -4 | 52% | 162 | 1.05 | -4 (-0.3) | +0.12 (+1.6) |
| FII fut long ratio down | BANKNIFTY | 952 | -4 | +11 | 54% | 157 | 0.95 | +4 (+0.3) | -0.12 (-1.6) |
| FII fut ratio above 60d median | BANKNIFTY | 934 | +9 | -0 | 53% | 161 | 0.92 | +3 (+0.2) | +0.07 (+0.9) |
| FII fut ratio below 60d median | BANKNIFTY | 984 | -0 | +9 | 53% | 160 | 1.08 | -3 (-0.2) | -0.07 (-0.9) |
| Client fut ratio down | BANKNIFTY | 963 | +4 | +3 | 52% | 163 | 1.01 | +7 (+0.6) | +0.09 (+1.2) |
| Client fut ratio up | BANKNIFTY | 971 | +3 | +4 | 54% | 157 | 0.99 | -7 (-0.6) | -0.09 (-1.2) |
| FII option net up | BANKNIFTY | 942 | +3 | +4 | 52% | 157 | 0.95 | -1 (-0.1) | +0.05 (+0.6) |
| FII option net down | BANKNIFTY | 992 | +4 | +3 | 53% | 162 | 1.05 | +1 (+0.1) | -0.05 (-0.6) |
| Pro fut net up | BANKNIFTY | 979 | -2 | +10 | 53% | 155 | 0.96 | +10 (+1.0) | -0.03 (-0.4) |
| Pro fut net down | BANKNIFTY | 955 | +10 | -2 | 53% | 164 | 1.05 | -10 (-1.0) | +0.03 (+0.4) |
| PCR up | BANKNIFTY | 899 | +3 | +5 | 50% | 158 | 0.96 | -7 (-0.7) | -0.03 (-0.4) |
| PCR down | BANKNIFTY | 1033 | +5 | +3 | 55% | 162 | 1.04 | +7 (+0.7) | +0.03 (+0.4) |
| PCR above 60d median | BANKNIFTY | 971 | +10 | -2 | 53% | 150 | 0.92 | +10 (+0.8) | +0.04 (+0.5) |
| PCR below 60d median | BANKNIFTY | 947 | -2 | +10 | 53% | 171 | 1.09 | -10 (-0.8) | -0.04 (-0.5) |
| Max pain above spot | BANKNIFTY | 981 | +5 | +3 | 54% | 170 | 1.12 | +6 (+0.5) | +0.09 (+1.0) |
| Max pain below spot | BANKNIFTY | 953 | +3 | +5 | 52% | 149 | 0.89 | -6 (-0.5) | -0.09 (-1.0) |
| Spot below wall midpoint | BANKNIFTY | 1135 | +5 | +3 | 54% | 164 | 1.03 | +13 (+1.1) | +0.01 (+0.2) |
| Spot above wall midpoint | BANKNIFTY | 799 | +3 | +5 | 51% | 155 | 0.97 | -13 (-1.1) | -0.01 (-0.2) |
| Trapped call writers dominate | BANKNIFTY | 1078 | +2 | +6 | 52% | 145 | 0.88 | -11 (-0.8) | -0.06 (-0.7) |
| Trapped put writers dominate | BANKNIFTY | 856 | +6 | +2 | 54% | 179 | 1.14 | +11 (+0.8) | +0.06 (+0.7) |
| Trapped fut shorts dominate | BANKNIFTY | 1084 | +11 | -5 | 53% | 144 | 0.93 | +2 (+0.2) | +0.02 (+0.3) |
| Trapped fut longs dominate | BANKNIFTY | 848 | -5 | +11 | 53% | 180 | 1.07 | -2 (-0.2) | -0.02 (-0.3) |
| Abnormal option churn | BANKNIFTY | 157 | +17 | +3 | 57% | 177 | 0.97 | +47 (+2.4) | -0.05 (-0.2) |
| Abnormal intraday share | BANKNIFTY | 80 | -14 | +5 | 52% | 160 | 0.91 | -8 (-0.3) | -0.14 (-0.6) |
| Abnormal FII fut change | BANKNIFTY | 121 | +10 | +4 | 55% | 199 | 1.02 | +51 (+1.9) | +0.14 (+0.8) |
| Abnormal FII hedging | BANKNIFTY | 141 | +52 | -2 | 59% | 172 | 0.93 | -17 (-0.8) | -0.05 (-0.3) |
| Abnormal fresh OI | BANKNIFTY | 127 | -9 | +5 | 54% | 152 | 1.03 | -24 (-1.3) | -0.05 (-0.3) |
| Abnormal straddle pairs | BANKNIFTY | 102 | +12 | +4 | 51% | 136 | 0.80 | +25 (+1.2) | -0.23 (-0.9) |
| Any abnormal flag | BANKNIFTY | 571 | +10 | +2 | 55% | 163 | 0.92 | +11 (+0.9) | -0.01 (-0.1) |
| Fut long build-up | NIFTY | 374 | -7 | +5 | 52% | 109 | 0.96 | -36 (-3.1) | -0.08 (-0.8) |
| Fut short build-up | NIFTY | 341 | +1 | +3 | 56% | 128 | 1.07 | +7 (+0.6) | +0.01 (+0.1) |
| Fut short covering | NIFTY | 653 | +10 | -2 | 53% | 115 | 0.90 | +19 (+2.0) | -0.00 (-0.1) |
| Fut long unwinding | NIFTY | 566 | -0 | +3 | 51% | 128 | 1.10 | -4 (-0.4) | +0.05 (+0.6) |
| FII fut long ratio up | NIFTY | 983 | +10 | -5 | 53% | 122 | 1.01 | -3 (-0.3) | +0.08 (+1.0) |
| FII fut long ratio down | NIFTY | 953 | -5 | +10 | 53% | 117 | 0.99 | +3 (+0.3) | -0.08 (-1.0) |
| FII fut ratio above 60d median | NIFTY | 935 | +9 | -3 | 52% | 116 | 0.89 | +1 (+0.1) | +0.04 (+0.4) |
| FII fut ratio below 60d median | NIFTY | 985 | -3 | +9 | 54% | 123 | 1.12 | -1 (-0.1) | -0.04 (-0.4) |
| Client fut ratio down | NIFTY | 964 | +6 | -2 | 54% | 124 | 1.04 | +9 (+1.0) | +0.07 (+0.9) |
| Client fut ratio up | NIFTY | 972 | -2 | +6 | 52% | 116 | 0.96 | -9 (-1.0) | -0.07 (-0.9) |
| FII option net up | NIFTY | 942 | +5 | +0 | 53% | 120 | 1.04 | +2 (+0.2) | +0.07 (+0.9) |
| FII option net down | NIFTY | 994 | +0 | +5 | 53% | 119 | 0.96 | -2 (-0.2) | -0.07 (-0.9) |
| Pro fut net up | NIFTY | 980 | +1 | +4 | 53% | 118 | 0.95 | +16 (+1.9) | -0.06 (-0.8) |
| Pro fut net down | NIFTY | 956 | +4 | +1 | 53% | 122 | 1.05 | -16 (-1.9) | +0.06 (+0.8) |
| PCR up | NIFTY | 891 | +0 | +4 | 51% | 119 | 0.95 | -2 (-0.3) | -0.00 (-0.0) |
| PCR down | NIFTY | 1044 | +4 | +0 | 54% | 121 | 1.05 | +2 (+0.3) | +0.00 (+0.0) |
| PCR above 60d median | NIFTY | 970 | +7 | -2 | 53% | 116 | 0.99 | +1 (+0.1) | +0.09 (+1.0) |
| PCR below 60d median | NIFTY | 950 | -2 | +7 | 53% | 124 | 1.01 | -1 (-0.1) | -0.09 (-1.0) |
| Max pain above spot | NIFTY | 866 | +6 | -1 | 55% | 132 | 1.14 | +2 (+0.2) | +0.03 (+0.4) |
| Max pain below spot | NIFTY | 1070 | -1 | +6 | 51% | 110 | 0.87 | -2 (-0.2) | -0.03 (-0.4) |
| Spot below wall midpoint | NIFTY | 1050 | +5 | -1 | 53% | 119 | 1.05 | +1 (+0.1) | -0.05 (-0.7) |
| Spot above wall midpoint | NIFTY | 886 | -1 | +5 | 53% | 120 | 0.95 | -1 (-0.1) | +0.05 (+0.7) |
| Trapped call writers dominate | NIFTY | 1128 | +2 | +4 | 53% | 107 | 0.87 | +4 (+0.4) | -0.01 (-0.1) |
| Trapped put writers dominate | NIFTY | 807 | +4 | +2 | 53% | 138 | 1.15 | -4 (-0.4) | +0.01 (+0.1) |
| Trapped fut shorts dominate | NIFTY | 1148 | +2 | +3 | 53% | 107 | 0.86 | +2 (+0.2) | -0.03 (-0.3) |
| Trapped fut longs dominate | NIFTY | 788 | +3 | +2 | 53% | 139 | 1.17 | -2 (-0.2) | +0.03 (+0.3) |
| Abnormal option churn | NIFTY | 157 | +12 | +2 | 55% | 132 | 1.07 | +40 (+2.5) | -0.05 (-0.3) |
| Abnormal intraday share | NIFTY | 80 | -4 | +3 | 51% | 100 | 0.86 | -8 (-0.4) | +0.07 (+0.4) |
| Abnormal FII fut change | NIFTY | 121 | +14 | +2 | 58% | 157 | 1.16 | +40 (+2.1) | +0.08 (+0.5) |
| Abnormal FII hedging | NIFTY | 141 | +20 | +2 | 57% | 131 | 1.00 | -8 (-0.4) | +0.03 (+0.2) |
| Abnormal fresh OI | NIFTY | 138 | -1 | +3 | 57% | 121 | 1.04 | -0 (-0.0) | -0.06 (-0.4) |
| Abnormal straddle pairs | NIFTY | 81 | -21 | +4 | 52% | 117 | 1.01 | +24 (+1.2) | +0.03 (+0.2) |
| Any abnormal flag | NIFTY | 574 | +6 | +1 | 55% | 128 | 1.03 | +18 (+1.7) | +0.04 (+0.4) |

## 5 sessions after (next open to close of t+5)

Mean move and |move| in bp on event days, all years; Up = share of event days the index rose; Size = |move| relative to VIX vs other days (1.00 = same); b and t: holdout effect (direction bp / log size).

| Event | Index | Days | Mean | Other days | Up | Mean abs | Size | Dir b hold (t) | Size b hold (t) |
|---|---|---|---|---|---|---|---|---|---|
| Fut long build-up | BANKNIFTY | 366 | +32 | +8 | 55% | 206 | 1.01 | -3 (-0.1) | -0.01 (-0.1) |
| Fut short build-up | BANKNIFTY | 360 | -22 | +21 | 49% | 238 | 1.02 | -27 (-1.4) | -0.02 (-0.2) |
| Fut short covering | BANKNIFTY | 640 | +18 | +10 | 54% | 220 | 1.01 | +5 (+0.4) | +0.06 (+0.8) |
| Fut long unwinding | BANKNIFTY | 563 | +16 | +11 | 53% | 208 | 0.96 | +16 (+1.1) | -0.06 (-0.7) |
| FII fut long ratio up | BANKNIFTY | 980 | +17 | +8 | 53% | 221 | 1.06 | +3 (+0.2) | +0.10 (+1.3) |
| FII fut long ratio down | BANKNIFTY | 953 | +8 | +17 | 53% | 213 | 0.95 | -3 (-0.2) | -0.10 (-1.3) |
| FII fut ratio above 60d median | BANKNIFTY | 932 | +17 | +10 | 53% | 217 | 0.92 | -0 (-0.0) | +0.05 (+0.4) |
| FII fut ratio below 60d median | BANKNIFTY | 985 | +10 | +17 | 53% | 219 | 1.08 | +0 (+0.0) | -0.05 (-0.4) |
| Client fut ratio down | BANKNIFTY | 962 | +17 | +8 | 54% | 226 | 1.09 | +17 (+1.1) | +0.19 (+2.5) |
| Client fut ratio up | BANKNIFTY | 971 | +8 | +17 | 51% | 208 | 0.92 | -17 (-1.1) | -0.19 (-2.5) |
| FII option net up | BANKNIFTY | 941 | +16 | +9 | 54% | 219 | 1.00 | +8 (+0.7) | -0.03 (-0.4) |
| FII option net down | BANKNIFTY | 992 | +9 | +16 | 52% | 215 | 1.00 | -8 (-0.7) | +0.03 (+0.4) |
| Pro fut net up | BANKNIFTY | 978 | +9 | +17 | 52% | 208 | 0.95 | +5 (+0.4) | -0.02 (-0.2) |
| Pro fut net down | BANKNIFTY | 955 | +17 | +9 | 53% | 226 | 1.05 | -5 (-0.4) | +0.02 (+0.2) |
| PCR up | BANKNIFTY | 898 | +22 | +5 | 53% | 214 | 0.97 | +7 (+0.6) | -0.04 (-0.6) |
| PCR down | BANKNIFTY | 1033 | +5 | +22 | 53% | 219 | 1.03 | -7 (-0.6) | +0.04 (+0.6) |
| PCR above 60d median | BANKNIFTY | 971 | +30 | -4 | 55% | 210 | 1.08 | +19 (+1.0) | +0.18 (+1.9) |
| PCR below 60d median | BANKNIFTY | 946 | -4 | +30 | 51% | 226 | 0.92 | -19 (-1.0) | -0.18 (-1.9) |
| Max pain above spot | BANKNIFTY | 981 | +11 | +14 | 52% | 231 | 1.09 | +24 (+1.3) | +0.09 (+1.0) |
| Max pain below spot | BANKNIFTY | 952 | +14 | +11 | 54% | 202 | 0.92 | -24 (-1.3) | -0.09 (-1.0) |
| Spot below wall midpoint | BANKNIFTY | 1135 | +14 | +10 | 53% | 221 | 0.95 | +21 (+1.1) | -0.12 (-1.3) |
| Spot above wall midpoint | BANKNIFTY | 798 | +10 | +14 | 52% | 211 | 1.06 | -21 (-1.1) | +0.12 (+1.3) |
| Trapped call writers dominate | BANKNIFTY | 1077 | +14 | +11 | 55% | 195 | 0.91 | -14 (-0.7) | -0.06 (-0.6) |
| Trapped put writers dominate | BANKNIFTY | 856 | +11 | +14 | 51% | 244 | 1.10 | +14 (+0.7) | +0.06 (+0.6) |
| Trapped fut shorts dominate | BANKNIFTY | 1083 | +24 | -2 | 54% | 195 | 0.94 | -0 (-0.0) | -0.02 (-0.2) |
| Trapped fut longs dominate | BANKNIFTY | 848 | -2 | +24 | 51% | 245 | 1.06 | +0 (+0.0) | +0.02 (+0.2) |
| Abnormal option churn | BANKNIFTY | 157 | +21 | +12 | 51% | 246 | 1.05 | +54 (+1.9) | +0.12 (+0.9) |
| Abnormal intraday share | BANKNIFTY | 79 | -14 | +14 | 49% | 209 | 0.97 | -23 (-0.6) | +0.08 (+0.5) |
| Abnormal FII fut change | BANKNIFTY | 121 | +10 | +13 | 51% | 263 | 1.00 | +55 (+1.6) | +0.11 (+0.7) |
| Abnormal FII hedging | BANKNIFTY | 141 | +78 | +5 | 61% | 246 | 0.93 | -0 (-0.0) | -0.33 (-1.6) |
| Abnormal fresh OI | BANKNIFTY | 127 | -12 | +15 | 49% | 207 | 1.04 | -19 (-0.7) | +0.11 (+0.8) |
| Abnormal straddle pairs | BANKNIFTY | 102 | +60 | +10 | 65% | 203 | 1.05 | +64 (+2.2) | -0.02 (-0.1) |
| Any abnormal flag | BANKNIFTY | 570 | +17 | +11 | 53% | 225 | 0.99 | +17 (+1.0) | -0.02 (-0.2) |
| Fut long build-up | NIFTY | 373 | +2 | +13 | 51% | 144 | 0.78 | -49 (-3.2) | -0.26 (-1.9) |
| Fut short build-up | NIFTY | 341 | +4 | +13 | 55% | 174 | 1.11 | -7 (-0.5) | +0.01 (+0.1) |
| Fut short covering | NIFTY | 653 | +27 | +3 | 55% | 160 | 1.06 | +27 (+2.0) | +0.16 (+2.1) |
| Fut long unwinding | NIFTY | 565 | +3 | +14 | 51% | 173 | 1.05 | +7 (+0.5) | -0.03 (-0.3) |
| FII fut long ratio up | NIFTY | 981 | +14 | +8 | 54% | 165 | 1.03 | -1 (-0.1) | +0.12 (+1.4) |
| FII fut long ratio down | NIFTY | 953 | +8 | +14 | 52% | 161 | 0.97 | +1 (+0.1) | -0.12 (-1.4) |
| FII fut ratio above 60d median | NIFTY | 933 | +20 | +3 | 53% | 158 | 0.84 | +3 (+0.1) | -0.07 (-0.7) |
| FII fut ratio below 60d median | NIFTY | 985 | +3 | +20 | 53% | 168 | 1.19 | -3 (-0.1) | +0.07 (+0.7) |
| Client fut ratio down | NIFTY | 963 | +15 | +7 | 55% | 169 | 1.08 | +14 (+1.2) | +0.15 (+2.0) |
| Client fut ratio up | NIFTY | 971 | +7 | +15 | 51% | 157 | 0.92 | -14 (-1.2) | -0.15 (-2.0) |
| FII option net up | NIFTY | 941 | +17 | +6 | 55% | 162 | 0.98 | +9 (+0.9) | +0.05 (+0.7) |
| FII option net down | NIFTY | 993 | +6 | +17 | 51% | 163 | 1.03 | -9 (-0.9) | -0.05 (-0.7) |
| Pro fut net up | NIFTY | 979 | +8 | +14 | 53% | 161 | 1.00 | +10 (+0.9) | +0.05 (+0.6) |
| Pro fut net down | NIFTY | 955 | +14 | +8 | 53% | 165 | 1.00 | -10 (-0.9) | -0.05 (-0.6) |
| PCR up | NIFTY | 890 | +10 | +12 | 52% | 165 | 1.01 | -5 (-0.5) | +0.11 (+1.5) |
| PCR down | NIFTY | 1043 | +12 | +10 | 53% | 161 | 0.99 | +5 (+0.5) | -0.11 (-1.5) |
| PCR above 60d median | NIFTY | 969 | +20 | +3 | 54% | 158 | 0.97 | -5 (-0.3) | +0.10 (+1.1) |
| PCR below 60d median | NIFTY | 949 | +3 | +20 | 52% | 169 | 1.03 | +5 (+0.3) | -0.10 (-1.1) |
| Max pain above spot | NIFTY | 865 | +10 | +12 | 52% | 179 | 1.12 | +6 (+0.4) | +0.04 (+0.5) |
| Max pain below spot | NIFTY | 1069 | +12 | +10 | 54% | 150 | 0.89 | -6 (-0.4) | -0.04 (-0.5) |
| Spot below wall midpoint | NIFTY | 1049 | +17 | +4 | 53% | 164 | 1.04 | -2 (-0.1) | -0.02 (-0.3) |
| Spot above wall midpoint | NIFTY | 885 | +4 | +17 | 53% | 162 | 0.96 | +2 (+0.1) | +0.02 (+0.3) |
| Trapped call writers dominate | NIFTY | 1127 | +15 | +6 | 54% | 147 | 0.87 | +6 (+0.4) | -0.03 (-0.3) |
| Trapped put writers dominate | NIFTY | 806 | +6 | +15 | 51% | 185 | 1.15 | -6 (-0.4) | +0.03 (+0.3) |
| Trapped fut shorts dominate | NIFTY | 1146 | +11 | +11 | 53% | 145 | 0.83 | -3 (-0.2) | -0.13 (-1.3) |
| Trapped fut longs dominate | NIFTY | 788 | +11 | +11 | 53% | 190 | 1.21 | +3 (+0.2) | +0.13 (+1.3) |
| Abnormal option churn | NIFTY | 157 | +20 | +11 | 58% | 184 | 1.09 | +53 (+2.4) | +0.09 (+0.7) |
| Abnormal intraday share | NIFTY | 79 | +11 | +11 | 49% | 146 | 0.74 | -16 (-0.6) | -0.17 (-0.8) |
| Abnormal FII fut change | NIFTY | 121 | +21 | +11 | 57% | 204 | 1.17 | +44 (+1.7) | +0.19 (+1.4) |
| Abnormal FII hedging | NIFTY | 141 | +52 | +10 | 62% | 163 | 0.91 | +26 (+1.0) | -0.32 (-1.7) |
| Abnormal fresh OI | NIFTY | 138 | -7 | +13 | 46% | 152 | 0.91 | -12 (-0.6) | +0.07 (+0.6) |
| Abnormal straddle pairs | NIFTY | 81 | -4 | +12 | 56% | 161 | 1.15 | +47 (+2.1) | +0.03 (+0.2) |
| Any abnormal flag | NIFTY | 573 | +16 | +9 | 54% | 169 | 0.99 | +28 (+2.0) | -0.03 (-0.3) |
