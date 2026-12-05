[![make.fun](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/davidfrancis-bit/makefun-btc-ledger-entry/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/davidfrancis-bit/makefun-btc-ledger-entry/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

# BTC Ledger — trend bot for ETH / SOL / RAY vs BTC

An entry for the [BTC Ledger bounty on make.fun](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4).

The bot starts with 1.0 BTC of paper money and trades ETH, SOL and RAY
against BTC on 15-minute candles. It is a strict trend follower: it only buys
when an asset is in a confirmed uptrend (fast moving average above the slow
one, the slow average itself rising, and the price sitting well above the slow
average — or breaking to a new 12-step high), risks 50% of total holdings per
entry, holds at most two positions at once, and exits on a 5% trailing stop or
when the fast average falls back below the slow one. It never trades in the
last 24 steps of the window, so no order is left hanging at the close.

## Files

- `main.py` — the bot. Pure Python 3 standard library, no dependencies.
  Reads one JSON candle per line on stdin, writes exactly one JSON decision
  per line on stdout.
- `STRATEGY.md` — how the bot decides, in plain language.
- `LICENSE` — MIT.

## Run

```sh
python3 main.py < candles.ndjson
```

Input line (one per candle, per asset, in the order ETH, SOL, RAY):

```json
{"asset":"ETH","t":1796084100000,"open":"1667100457000000","high":"...","low":"...","close":"1663209012000000","volume":"0"}
```

Prices are decimal integer strings in pBTC per whole unit (1 BTC =
1,000,000,000,000 pBTC). Output line:

```json
{"action":"hold"}
{"action":"buy","pct":50}
{"action":"sell","pct":100}
```

## Local results (practice window, Dec 1–4 2026)

Scored with an exact integer re-implementation of the harness engine
(0.3% fee per fill, fills at the next candle open, 20–100% of holdings per
trade, score = final BTC × (1 − worst drawdown)):

| strategy | score | final BTC | worst drawdown | trades |
| --- | --- | --- | --- | --- |
| hold (no trades) | 1.0000 | 1.0000 | 0.00% | 0 |
| buy-and-hold ETH | 1.0689 | 1.0886 | 1.81% | 1 |
| buy-and-hold SOL | 1.0261 | 1.0644 | 3.60% | 1 |
| buy-and-hold RAY | 1.0404 | 1.0921 | 4.73% | 1 |
| **this bot** | **1.0421** | **1.0642** | **2.08%** | **4** |

The practice window was an alt-bull market (BTC −11.3% in USD while the
BTC-quoted alts rose 7–10%), so buy-and-hold looks strong there. The bot
gives up some of that upside in exchange for defence: on the same data run
backwards (a bear-market proxy) it makes zero trades and scores exactly
1.0000, while looser trend settings lose ~3%. The final window (Dec 11–14)
is a different regime, so the bot is tuned for the average of the two, not
for the practice number alone.

## Determinism

The bot is fully deterministic: integer arithmetic only, no randomness, no
wall-clock or network use. Two runs over the same 864-line practice feed
produce byte-identical output.
