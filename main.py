#!/usr/bin/env python3
"""BTC Ledger bot (make.fun bounty u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4).

Reads one JSON candle line per asset (ETH, SOL, RAY, quoted in BTC) on stdin and
answers each with one JSON decision line on stdout: hold, or buy/sell N percent
of total holdings (N a whole number 20..100).

Strategy: per-asset trend following with a trailing stop. All decisions use exact
integer (basis-point) arithmetic on the pBTC closes, so runs are deterministic.

The bot tracks its own portfolio exactly as the house engine does, so its sizing
is always consistent with what the engine will accept:
  - BTC balance starts at 1,000,000,000,000 pBTC; positions are quantities in
    1e-12 units; value(q, p) = floor(q * p / 10^12).
  - A buy of N spends floor(E * N / 100) pBTC and fills at the asset's next
    candle open, quantity floor(floor(spend * 9970 / 10000) * 10^12 / open).
  - A sell of N sells floor(floor(E * N / 100) * 10^12 / latest close) units
    (or the whole position), proceeds floor(value(qty, open) * 9970 / 10000).
  - Total holdings E = BTC balance + every position at its latest close.
Pending orders settle when the asset's next line arrives, at that line's open.
"""
import json
import sys

START_PBTC = 1_000_000_000_000
FEE_NUM = 9970
FEE_DEN = 10000
SCALE = 10**12

# --- Strategy parameters (tuned on the practice window; see STRATEGY.md) ---
FAST = 12           # fast moving-average window, in steps (15 min each)
SLOW = 48           # slow moving-average window, in steps
ENTRY_MOM_BPS = 250 # buy only if close is this far above the slow MA (basis points)
SIZE_PCT = 50       # percent of total holdings per entry
TRAIL_BPS = 500     # trailing stop: sell if close falls this far below the peak since entry
TP_BPS = 0          # take profit: sell if close rises this far above entry (0 = disabled)
TIME_STOP = 0       # sell after this many steps held (0 = disabled)
MAX_POS = 2         # maximum simultaneous positions
ENTRY_BLOCK_LAST = 24  # do not open new positions in the last N steps
SLOW_RISING = 1     # 1 = enter only while the slow MA itself is rising
BO_WINDOW = 12      # breakout entry: buy on a new high over this many steps (0 = off)
BO_BPS = 100        # breakout entry: close must exceed that high by this many bps
ASSETS = ("ETH", "SOL", "RAY")


def value(qty, price):
    """Value of qty (1e-12 units) at price (pBTC per whole unit), floored."""
    return (qty * price) // SCALE


class Bot:
    def __init__(self, fast=FAST, slow=SLOW, entry_mom_bps=ENTRY_MOM_BPS,
                 size_pct=SIZE_PCT, trail_bps=TRAIL_BPS, tp_bps=TP_BPS,
                 time_stop=TIME_STOP, max_pos=MAX_POS,
                 entry_block_last=ENTRY_BLOCK_LAST, slow_rising=SLOW_RISING,
                 bo_window=BO_WINDOW, bo_bps=BO_BPS):
        self.fast = fast
        self.slow = slow
        self.entry_mom_bps = entry_mom_bps
        self.size_pct = size_pct
        self.trail_bps = trail_bps
        self.tp_bps = tp_bps
        self.time_stop = time_stop
        self.max_pos = max_pos
        self.entry_block_last = entry_block_last
        self.slow_rising = slow_rising
        self.bo_window = bo_window
        self.bo_bps = bo_bps
        self.btc = START_PBTC
        self.pos = {a: 0 for a in ASSETS}
        self.latest_close = {a: 0 for a in ASSETS}
        self.closes = {a: [] for a in ASSETS}
        self.pending = {a: None for a in ASSETS}  # (kind, spend_or_qty)
        self.entry_price = {a: 0 for a in ASSETS}
        self.peak = {a: 0 for a in ASSETS}
        self.held_steps = {a: 0 for a in ASSETS}
        self.prev_fast = {a: 0 for a in ASSETS}
        self.prev_slow = {a: 0 for a in ASSETS}
        self.steps_seen = {a: 0 for a in ASSETS}

    def total_holdings(self):
        total = self.btc
        for a in ASSETS:
            if self.pos[a]:
                total += value(self.pos[a], self.latest_close[a])
        return total

    def pending_buy_spend(self):
        return sum(p[1] for p in self.pending.values()
                   if p is not None and p[0] == "buy")

    def _settle_pending(self, asset, line):
        """Settle this asset's pending order at the line's open, if any."""
        p = self.pending[asset]
        if p is None:
            return
        self.pending[asset] = None
        open_price = int(line["open"])
        if p[0] == "buy":
            spend = p[1]
            qty = ((spend * FEE_NUM // FEE_DEN) * SCALE) // open_price
            if qty == 0:
                return
            self.btc -= spend
            self.pos[asset] += qty
            self.entry_price[asset] = open_price
            self.peak[asset] = open_price
            self.held_steps[asset] = 0
        else:  # sell
            qty = p[1]
            if qty <= 0 or self.pos[asset] <= 0:
                return
            qty = min(qty, self.pos[asset])
            proceeds = (value(qty, open_price) * FEE_NUM) // FEE_DEN
            self.btc += proceeds
            self.pos[asset] -= qty
            if self.pos[asset] == 0:
                self.entry_price[asset] = 0
                self.peak[asset] = 0
                self.held_steps[asset] = 0

    def _ma(self, asset, window):
        hist = self.closes[asset]
        if len(hist) < window:
            return None
        return sum(hist[-window:]) // window

    def decide(self, line):
        asset = line["asset"]
        close = int(line["close"])
        self._settle_pending(asset, line)
        self.latest_close[asset] = close
        self.closes[asset].append(close)
        self.steps_seen[asset] += 1
        if self.pos[asset]:
            self.held_steps[asset] += 1
            if close > self.peak[asset]:
                self.peak[asset] = close
        fast = self._ma(asset, self.fast)
        slow = self._ma(asset, self.slow)
        if fast is None or slow is None or slow == 0:
            return {"action": "hold"}
        prev_fast = self.prev_fast[asset]
        self.prev_fast[asset] = fast
        prev_slow = self.prev_slow[asset]
        self.prev_slow[asset] = slow

        if self.pos[asset]:
            # --- exits ---
            if close * 10000 < self.peak[asset] * (10000 - self.trail_bps):
                return self._sell(asset, 100)
            if self.tp_bps and close * 10000 >= self.entry_price[asset] * (10000 + self.tp_bps):
                return self._sell(asset, 100)
            if fast < slow:
                return self._sell(asset, 100)
            if self.time_stop and self.held_steps[asset] >= self.time_stop:
                return self._sell(asset, 100)
            return {"action": "hold"}

        # --- entries ---
        if self.pending[asset] is not None:
            return {"action": "hold"}
        if self.steps_seen[asset] > 288 - self.entry_block_last:
            return {"action": "hold"}
        open_positions = sum(1 for a in ASSETS if self.pos[a])
        if open_positions >= self.max_pos:
            return {"action": "hold"}
        if any(p is not None and p[0] == "buy" for p in self.pending.values()):
            return {"action": "hold"}
        if not (fast > slow and close > slow):
            return {"action": "hold"}
        if prev_fast and fast < prev_fast:
            return {"action": "hold"}
        if self.slow_rising and prev_slow and slow < prev_slow:
            return {"action": "hold"}
        ma_ok = (close - slow) * 10000 // slow >= self.entry_mom_bps
        bo_ok = False
        hist = self.closes[asset]
        if self.bo_window and len(hist) > self.bo_window:
            prior_high = max(hist[-self.bo_window - 1:-1])
            bo_ok = (close - prior_high) * 10000 // prior_high >= self.bo_bps
        if not (ma_ok or bo_ok):
            return {"action": "hold"}
        return self._buy(asset, self.size_pct)

    def _buy(self, asset, pct):
        total = self.total_holdings()
        spend = (total * pct) // 100
        if spend <= 0:
            return {"action": "hold"}
        if spend > self.btc - self.pending_buy_spend():
            return {"action": "hold"}
        self.pending[asset] = ("buy", spend)
        return {"action": "buy", "pct": pct}

    def _sell(self, asset, pct):
        if self.pos[asset] <= 0:
            return {"action": "hold"}
        total = self.total_holdings()
        amount = (total * pct) // 100
        qty = (amount * SCALE) // self.latest_close[asset]
        if qty >= self.pos[asset]:
            qty = self.pos[asset]
        if qty <= 0:
            return {"action": "hold"}
        self.pending[asset] = ("sell", qty)
        return {"action": "sell", "pct": pct}


def main():
    bot = Bot()
    out = sys.stdout
    for raw in sys.stdin:
        raw = raw.strip()
        if not raw:
            continue
        try:
            line = json.loads(raw)
            decision = bot.decide(line)
        except Exception:
            decision = {"action": "hold"}
        out.write(json.dumps(decision, separators=(",", ":")) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
