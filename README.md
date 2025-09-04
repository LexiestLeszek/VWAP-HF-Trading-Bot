# VWAP Crypto Trading Bot

## Overview

This Python bot implements a **VWAP-based long-only trading strategy** for multiple USDT crypto pairs on Binance. It monitors prices using **websocket streams** for real-time updates and simulates trading using a paper wallet by default.

The strategy is designed for educational purposes and is not financial advice. Always backtest and simulate before considering live trading.

---

## Strategy Description

* **Universe:** All `<symbol>/USDT` spot pairs available on Binance (limited by `MAX_PAIRS` to avoid rate limits).
* **Timeframe:** Configurable, default `1m` candles.
* **VWAP Calculation:** Uses a rolling window of the latest `VWAP_PERIOD` candles.
* **Entry Condition (Long-Only):**

  * Current price is below VWAP (considered "cheap" relative to recent volume-weighted price).
  * Price has dropped at least `DROP_PCT` (default 5%) from the recent high over `DROP_LOOKBACK` candles.
* **Exit Condition:**

  * Take profit when price increases by `TAKE_PROFIT_PCT` (default 10%) from entry.
  * Optional stop-loss at `STOP_LOSS_PCT` (default 5%) below entry price.
* **Position Sizing:**

  * Uses `ALLOCATION_PER_TRADE` fraction of available balance per trade.
  * Minimum order size enforced via `MIN_ORDER_USDT`.

---

## Features

* **Multi-pair support:** Monitors multiple USDT pairs simultaneously.
* **Websocket support:** Real-time ticker updates using Binance websocket streams.
* **Paper trading mode:** Default mode simulates trading without placing real orders.
* **Position persistence:** Closed trades saved to CSV (`vwap_positions_ws.csv`).
* **Logging:** Detailed logs saved to `vwap_bot_ws.log`.
* **Configurable parameters:** Easily change VWAP period, drop %, take profit %, stop-loss %, allocation per trade, and max monitored pairs.

---

## Requirements

* Python 3.8+
* Packages:

  ```bash
  pip install ccxt pandas numpy websocket-client
  ```

---

## Setup

1. **Clone or download the repository** containing `vwap_multi_crypto_bot_ws.py`.
2. **Adjust configuration** at the top of the script:

   ```python
   PAPER = True  # True for paper trading, False for live
   TIMEFRAME = "1m"
   VWAP_PERIOD = 20
   DROP_LOOKBACK = 60
   DROP_PCT = 0.05
   TAKE_PROFIT_PCT = 0.10
   STOP_LOSS_PCT = 0.05
   MAX_PAIRS = 30
   ALLOCATION_PER_TRADE = 0.02
   MIN_ORDER_USDT = 10
   ```
3. **(Optional)** If using live trading, input your Binance API keys and set `PAPER = False`. **Be very careful**; the current code assumes market fills at observed prices and is simplified.

---

## Running the Bot

```bash
python vwap_multi_crypto_bot_ws.py
```

* The bot will connect to Binance websocket streams.
* Prices and VWAPs will update in real-time.
* The paper wallet will simulate trades according to the strategy.
* Logs are printed to console and saved to `vwap_bot_ws.log`.
* Closed trades are saved to `vwap_positions_ws.csv`.

Press `Ctrl+C` to stop the bot gracefully. It will save any open positions to the CSV file.

---

## Notes & Recommendations

* **Paper Trading First:** Always test with `PAPER = True` before any live trading.
* **Fees & Slippage:** Not simulated in paper trading; in real trading, fees can significantly affect performance.
* **Backtesting:** For best results, consider implementing historical backtesting before live deployment.
* **Rate Limits:** Monitoring many pairs may hit exchange rate limits; start with fewer pairs and gradually increase.
* **Websocket Stability:** Ensure a reliable internet connection; reconnect logic may be needed for production use.

---

## License

This project is provided for educational purposes. No guarantees are provided regarding performance, reliability, or profitability. Use at your own risk.

---

## Not a fincnacial or investment advice!
