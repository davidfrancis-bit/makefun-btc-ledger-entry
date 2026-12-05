# Strategy note — BTC Ledger trend bot

## The game in one paragraph

Start with 1.0 BTC. Every 15 minutes the harness sends one candle per asset
(ETH, SOL, RAY, in that order) with prices quoted in BTC. I answer each
candle with hold, buy N% or sell N%, where N is a whole-number percent of my
total holdings (BTC + all positions at latest closes) between 20 and 100.
Every fill costs 0.3% and executes at the next candle's open, so an order on
the last step never fills. Score = final BTC × (1 − worst drawdown), so a
deep dip hurts exactly as much as the same percentage of lost upside. At
least one filled trade is required to take a prize.

## What the bot does

It is a strict trend follower with three entry gates, all of which must pass:

1. **Trend direction** — the 12-step (3h) moving average is above the
   48-step (12h) moving average, the fast average is rising, and the slow
   average is rising too. No counter-trend trades, ever.
2. **Momentum** — the close sits at least 2.5% above the slow average, OR
   the close breaks to a new high over the last 12 steps by at least 1%.
   The momentum gate is deliberately strict: in the practice window, looser
   gates entered 8+ times and whipsawed; the 2.5% gate entered 4 times.
3. **Room** — at most two positions at once, and no new entries in the last
   24 steps (6h) of the window.

Each entry risks 50% of total holdings. Exits are: a 5% trailing stop below
the highest close since entry, or the fast average falling back below the
slow one. There is no take-profit and no time stop — winners are allowed to
run, because the score rewards capturing a full trend and the trailing stop
is what protects the downside.

## Why it is built this way

The score is multiplicative in (1 − drawdown), so capital preservation
dominates: losing 5% to a drawdown costs the same as giving up 5% of final
wealth, and a trend reversal can do far worse than that. The practice window
(Dec 1–4) was an alt-bull market — BTC fell 11.3% in USD while BTC-quoted
ETH/SOL/RAY rose 7–10% — so a naive buy-and-hold looks unbeatable there
(ETH 1.0689). But the final window (Dec 11–14) is a different regime, and a
bot tuned to maximise the practice number would be fully invested into any
reversal. I therefore tuned on the average of the practice window and the
same data run backwards (a bear-market proxy): the chosen settings score
1.0421 on practice and exactly 1.0000 on the reversed data (zero trades —
it simply stays in BTC when there is no uptrend), while looser settings that
score 1.0413 on practice lose ~3.3% on the reversed data.

## Bookkeeping

The bot mirrors the engine in exact integers: it tracks BTC balance,
positions, pending orders (which settle at the next line's open price), and
total holdings at latest closes. A buy is capped so its spend never exceeds
available BTC after pending buys; a sell is capped at the position held. All
arithmetic is integer (prices are pBTC strings), there is no randomness, no
network and no clock — the output is fully deterministic.
