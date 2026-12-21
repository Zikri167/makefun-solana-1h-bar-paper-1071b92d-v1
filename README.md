# makefun-solana-1h-bar-paper-1071b92d-v1

[![make.fun · u-bryanphan-solana-1h-bar-paper-1071b92d](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-1071b92d.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-1071b92d?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-1071b92d)
[![rank](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-1071b92d/Zikri167/makefun-solana-1h-bar-paper-1071b92d-v1/rank.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-1071b92d/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-1071b92d)
[![reward](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-1071b92d/Zikri167/makefun-solana-1h-bar-paper-1071b92d-v1/reward.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-1071b92d?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-1071b92d)

A deterministic paper-trading bot for hourly Solana bars across seven
symbols (FARTCOIN, JITOSOL, POPCAT, RAY, SOL, WETH, WIF).

The strategy buys dips first: a symbol down at least 5% over 24 hours
whose last hour has stopped falling gets a large position. When at
least six of the seven symbols are green over 24 hours, the strongest
ones are ridden at a smaller size instead. Positions exit on a stop
loss, a take profit, a trailing giveback from the peak, or a time
limit, and a small late-window probe keeps the trade count above the
minimum. At most five positions are open at once, with a cooldown
after every sale.

## Run

```sh
python3 main.py
```

The bot speaks the bars-replay/v1 protocol on stdin/stdout using the
vendored shim in `vendor/makefun_bars.py`. Standard library only, no
clock, no randomness: the same bars always produce the same orders.

<sub>Entered on [make.fun](https://make.fun/?ref=63s6rw9w&utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-1071b92d)</sub>
