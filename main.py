"""Dip-first, trend-second paper bot for hourly Solana bars.

The idea is simple. A coin that has fallen hard over the last day but has
stopped falling in the last hour is a dip worth buying big. When almost
the whole board is green over the last day, strong coins are worth riding
at a smaller size. Positions leave on a stop, a target, a trailing
giveback, or a time limit, whichever comes first. Late in the window a
small probe trade keeps the trade count safely above the minimum.
Everything is deterministic: fixed symbol order, no clock, no random.
"""

import os
import sys

sys.path.insert(
    0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor")
)
import makefun_bars

SYMBOLS = ["FARTCOIN", "JITOSOL", "POPCAT", "RAY", "SOL", "WETH", "WIF"]
TOTAL_SCORED_BARS = 72
MAX_OPEN = 5
SLIPPAGE_BPS = 300
MIN_NOTIONAL = 1_000_000

# Close history per symbol, oldest first, warm-up bars included.
history = {symbol: [] for symbol in SYMBOLS}
# Bookkeeping for positions we opened: entry close (the close on the bar
# the buy was decided), highest close seen since, birth seq, probe flag.
open_meta = {}
# Symbol -> first seq at which it may be bought again after a sale.
cooldown_until = {}
# Buy plus sell orders issued so far in the scored window.
trades_projected = 0


def _return_over(symbol, bars_back):
    """Close-to-close return over bars_back bars, or None if too short."""
    closes = history[symbol]
    if len(closes) <= bars_back:
        return None
    base = closes[-1 - bars_back]
    if base <= 0:
        return None
    return closes[-1] / base - 1.0


def _latest_close(symbol):
    closes = history[symbol]
    return closes[-1] if closes else None


def on_batch(state, batch):
    global trades_projected

    for bar in batch.get("bars", []):
        symbol = bar.get("symbol")
        if symbol in history:
            close = int(bar["c"])
            if close > 0:
                history[symbol].append(close)

    if state.warming_up:
        return []

    scored = state.seq - state.warmup_bars
    if scored >= TOTAL_SCORED_BARS - 1:
        # Orders decided on the last scored bar can never fill usefully.
        return []

    # Forget bookkeeping for positions that are gone: sold positions, and
    # buys that never showed up in the account (rejected at the open).
    for symbol in list(open_meta):
        if symbol not in state.positions:
            if state.seq - open_meta[symbol]["born"] > 1:
                del open_meta[symbol]

    # Any held position we somehow have no notes on gets fresh notes at
    # the current close so the exit rules still apply to it.
    for symbol in SYMBOLS:
        if symbol in state.positions and symbol not in open_meta:
            close = _latest_close(symbol)
            if close:
                open_meta[symbol] = {
                    "entry": close,
                    "peak": close,
                    "born": state.seq,
                    "probe": False,
                }

    ret24 = {symbol: _return_over(symbol, 24) for symbol in SYMBOLS}
    ret6 = {symbol: _return_over(symbol, 6) for symbol in SYMBOLS}
    ret1 = {symbol: _return_over(symbol, 1) for symbol in SYMBOLS}
    breadth = sum(
        1 for symbol in SYMBOLS if ret24[symbol] is not None and ret24[symbol] > 0
    )

    orders = []
    sells_this_reply = 0

    # --- Exits first, in fixed symbol order. ---
    for symbol in SYMBOLS:
        holding = state.positions.get(symbol)
        meta = open_meta.get(symbol)
        if holding is None or meta is None:
            continue
        close = _latest_close(symbol)
        if not close or meta["entry"] <= 0:
            continue
        if close > meta["peak"]:
            meta["peak"] = close
        pnl = close / meta["entry"] - 1.0
        peak_pnl = meta["peak"] / meta["entry"] - 1.0
        giveback = (meta["peak"] - close) / meta["peak"] if meta["peak"] > 0 else 0.0
        age = state.seq - meta["born"]

        should_sell = (
            pnl <= -0.055
            or pnl >= 0.09
            or (peak_pnl >= 0.04 and giveback >= 0.012)
            or age >= 28
            or (meta["probe"] and age >= 3)
        )
        if should_sell and holding.qty > 0:
            orders.append(
                {
                    "side": "sell",
                    "symbol": symbol,
                    "qty": holding.qty,
                    "max_slippage_bps": SLIPPAGE_BPS,
                }
            )
            trades_projected += 1
            sells_this_reply += 1
            cooldown_until[symbol] = state.seq + 6

    # Symbols we already own or have a buy in flight for.
    held = set(state.positions)
    for symbol, meta in open_meta.items():
        if state.seq - meta["born"] <= 1:
            held.add(symbol)
    open_count = len([symbol for symbol in SYMBOLS if symbol in held])

    spent_this_reply = 0
    buys_this_reply = 0

    def try_buy(symbol, pct_of_equity, probe=False):
        nonlocal spent_this_reply, buys_this_reply, open_count
        global trades_projected
        if symbol in held:
            return False
        if state.seq < cooldown_until.get(symbol, -1):
            return False
        close = _latest_close(symbol)
        if not close:
            return False
        target = state.equity * pct_of_equity // 100
        room = state.weight_room(symbol)
        cash_left = state.cash - spent_this_reply
        notional = min(target, room, cash_left)
        if notional <= MIN_NOTIONAL:
            return False
        orders.append(
            {
                "side": "buy",
                "symbol": symbol,
                "notional_quote_units": int(notional),
                "max_slippage_bps": SLIPPAGE_BPS,
            }
        )
        spent_this_reply += notional
        buys_this_reply += 1
        trades_projected += 1
        open_count += 1
        held.add(symbol)
        open_meta[symbol] = {
            "entry": close,
            "peak": close,
            "born": state.seq,
            "probe": probe,
        }
        return True

    # --- Dip entries: deep 24h fall, last hour no longer falling. ---
    dip_candidates = [
        symbol
        for symbol in SYMBOLS
        if ret24[symbol] is not None
        and ret1[symbol] is not None
        and ret24[symbol] <= -0.05
        and ret1[symbol] >= -0.003
    ]
    dip_candidates.sort(key=lambda s: (ret24[s], SYMBOLS.index(s)))
    for symbol in dip_candidates:
        if open_count >= MAX_OPEN:
            break
        try_buy(symbol, 24)

    # --- Trend entries: broad strength, ride the strongest coins. ---
    if breadth >= 6:
        trend_candidates = [
            symbol
            for symbol in SYMBOLS
            if ret24[symbol] is not None
            and ret6[symbol] is not None
            and ret24[symbol] >= 0.05
            and ret6[symbol] > 0
        ]
        trend_candidates.sort(key=lambda s: (-ret24[s], SYMBOLS.index(s)))
        for symbol in trend_candidates:
            if open_count >= MAX_OPEN:
                break
            try_buy(symbol, 17)

    # --- Probe: late window, make sure the trade minimum is safe. ---
    open_after_sells = len(state.positions) - sells_this_reply
    # The probe obeys the same five-position ceiling as every other
    # entry; padding the trade count is never worth a sixth position.
    if (
        scored >= 36
        and buys_this_reply == 0
        and open_count < MAX_OPEN
        and trades_projected + open_after_sells < 11
    ):
        probe_candidates = [
            symbol
            for symbol in SYMBOLS
            if ret24[symbol] is not None and symbol not in held
        ]
        probe_candidates.sort(key=lambda s: (-ret24[s], SYMBOLS.index(s)))
        for symbol in probe_candidates:
            if try_buy(symbol, 8, probe=True):
                break

    return orders


if __name__ == "__main__":
    makefun_bars.run(on_batch)
