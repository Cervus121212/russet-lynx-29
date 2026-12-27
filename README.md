# russet-lynx-29

[![make.fun · predicted-forex-week-01](https://make.fun/badge/predicted-forex-week-01.svg)](https://make.fun/bounty/predicted-forex-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-forex-week-01)
[![rank](https://make.fun/badge/predicted-forex-week-01/Cervus121212/russet-lynx-29/rank.svg)](https://make.fun/bounty/predicted-forex-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-forex-week-01)
[![reward](https://make.fun/badge/predicted-forex-week-01/Cervus121212/russet-lynx-29/reward.svg)](https://make.fun/bounty/predicted-forex-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-forex-week-01)

Arunika FX Compass — small-size majors trend bot racing live on predicted.gg
across five forex trading days. Ranked by MPPM (gamma = 10), so variance is
the enemy: about 6% of equity notional per pair (EUR/USD, GBP/USD, AUD/USD,
USD/CAD, USD/CHF on Kraken), at most four pairs at once, fast/slow trend
agreement before entry, hard stop and take-profit per position, a daily
profit lock and loss stop, and flat before every 17:00 New York rollover so
no overnight financing or holiday gap is carried. Every race order is tagged
`mf1.<commit8>.<n>`.

`main.py` is the offline sandbox entrypoint: it validates and copies
`PREDICTED.json` (bind-by-receipt for the fresh predicted.gg agent) to
`/output/PREDICTED.json`. `bot.py` is the live trader on the entrant's own
machine; its predicted.gg key comes from the environment, never committed.
