"""
VWAP Multi-Crypto Long-Only Trading Bot (paper trading by default)

Strategy summary:
- Universe: all <symbol>/USDT spot pairs available on the exchange (Binance by default).
- Timeframe: configurable (default 1m).
- VWAP uses a rolling lookback window (VWAP_PERIOD) computed on the latest candles.
- Buy condition (long-only):
* Current price is below VWAP (price is "cheap" relative to recent volume-weighted price), AND
* Price has dropped >= DROP_PCT (default 5%) vs the recent high over DROP_LOOKBACK candles.
- Sell condition: exit when price rises >= TAKE_PROFIT_PCT (default 10%) from entry price.
- Optional stop-loss (STOP_LOSS_PCT, default 5%).

Features:
- Uses Binance websocket streams for live price updates.
- Paper trading mode with simulated USDT balance and bookkeeping.
- Logging, simple persistence (positions saved to CSV).
- Configurable parameters for VWAP period, drop %, take profit %, stop-loss %, allocation per trade, and max monitored pairs.

Dependencies: ccxt, pandas, numpy, websocket-client
Install: pip install ccxt pandas numpy websocket-client

This code is educational and not investment advice.
"""

import ccxt
import pandas as pd
import numpy as np
import math
import random
import logging
import os
from datetime import datetime
from threading import Thread
import websocket
import json
import time

# -----------------------------
# Configuration
# -----------------------------
EXCHANGE_ID = "binance"
PAPER = True
TIMEFRAME = "1m"
VWAP_PERIOD = 20
DROP_LOOKBACK = 60
DROP_PCT = 0.05
TAKE_PROFIT_PCT = 0.10
STOP_LOSS_PCT = 0.05
MAX_PAIRS = 30
ALLOCATION_PER_TRADE = 0.02
MIN_ORDER_USDT = 10
LOG_FILE = "vwap_bot_ws.log"
POSITIONS_FILE = "vwap_positions_ws.csv"

# -----------------------------
# Logging
# -----------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# -----------------------------
# Paper wallet
# -----------------------------
class PaperWallet:
    def __init__(self, starting_balance_usdt=10000.0):
        self.balance = starting_balance_usdt
        self.locked = 0.0
        self.positions = {}
        self.history = []

    def available(self):
        return self.balance - self.locked

    def open_position(self, symbol, entry_price, size_base, notional_usdt, target_price, stop_loss):
        self.positions[symbol] = {
            'entry_price': float(entry_price),
            'size': float(size_base),
            'notional': float(notional_usdt),
            'target_price': float(target_price),
            'stop_loss': float(stop_loss),
            'opened_at': datetime.utcnow().isoformat()
        }
        self.locked += notional_usdt
        logger.info("[PAPER] Opened %s position: entry=%.8f size=%.6f notional=%.2f", symbol, entry_price, size_base, notional_usdt)

    def close_position(self, symbol, exit_price):
        pos = self.positions.pop(symbol, None)
        if not pos:
            return None
        pnl = pos['size'] * (exit_price - pos['entry_price'])
        self.locked -= pos['notional']
        self.balance += pnl
        self.history.append({
            'symbol': symbol,
            'entry_price': pos['entry_price'],
            'exit_price': exit_price,
            'size': pos['size'],
            'pnl': pnl,
            'opened_at': pos['opened_at'],
            'closed_at': datetime.utcnow().isoformat()
        })
        logger.info("[PAPER] Closed %s: exit=%.8f pnl=%.2f new_balance=%.2f", symbol, exit_price, pnl, self.balance)
        return pnl

    def save_positions(self, path=POSITIONS_FILE):
        if self.history:
            df = pd.DataFrame(self.history)
            if os.path.exists(path):
                df.to_csv(path, mode='a', header=False, index=False)
            else:
                df.to_csv(path, index=False)

# -----------------------------
# VWAP calculation
# -----------------------------
def calculate_vwap(df, period=VWAP_PERIOD):
    if df is None or len(df) < 2:
        return None
    df_recent = df.tail(period).copy()
    typical_price = (df_recent["high"] + df_recent["low"] + df_recent["close"]) / 3.0
    tp_vol = typical_price * df_recent["volume"]
    cum_tp_vol = tp_vol.cumsum()
    cum_vol = df_recent["volume"].cumsum()
    vwap_series = cum_tp_vol / cum_vol
    return vwap_series.iloc[-1]

# -----------------------------
# VWAP Bot with Websocket
# -----------------------------
class VWAPBotWS:
    def __init__(self, wallet, symbols):
        self.wallet = wallet
        self.symbols = symbols
        self.prices = {s: None for s in symbols}
        self.vwaps = {s: None for s in symbols}
        self.dfs = {s: pd.DataFrame() for s in symbols}

    def fetch_initial_data(self, exchange):
        for s in self.symbols:
            try:
                ohlcv = exchange.fetch_ohlcv(s, timeframe=TIMEFRAME, limit=VWAP_PERIOD + DROP_LOOKBACK)
                df = pd.DataFrame(ohlcv, columns=["timestamp", "open", "high", "low", "close", "volume"])
                df["timestamp"] = pd.to_datetime(df["timestamp"], unit='ms')
                self.dfs[s] = df
                self.vwaps[s] = calculate_vwap(df)
                self.prices[s] = df['close'].iloc[-1]
            except Exception as e:
                logger.warning("Failed initial fetch for %s: %s", s, e)

    def on_message(self, ws, message):
        data = json.loads(message)
        s = data['s']
        price = float(data['c'])
        self.prices[s] = price
        # Update df
        df = self.dfs[s]
        new_row = pd.DataFrame([{"timestamp": pd.to_datetime(data['T'], unit='ms'),
                                 "open": price, "high": price, "low": price, "close": price, "volume": float(data['v'])}])
        df = pd.concat([df, new_row], ignore_index=True)
        self.dfs[s] = df.tail(VWAP_PERIOD + DROP_LOOKBACK)
        self.vwaps[s] = calculate_vwap(self.dfs[s])
        self.evaluate_symbol(s)

    def evaluate_symbol(self, symbol):
        price = self.prices[symbol]
        vwap = self.vwaps[symbol]
        if price is None or vwap is None:
            return

        df = self.dfs[symbol]
        recent_high = df['close'].tail(DROP_LOOKBACK).max()
        drop_pct = (recent_high - price) / recent_high if recent_high > 0 else 0.0
        in_position = (symbol in self.wallet.positions)

        # Exit logic
        if in_position:
            pos = self.wallet.positions[symbol]
            if price >= pos['target_price'] or price <= pos['stop_loss']:
                self.wallet.close_position(symbol, price)
            return

        # Entry logic
        if price < vwap and drop_pct >= DROP_PCT:
            deploy_usdt = max(self.wallet.available() * ALLOCATION_PER_TRADE, 0)
            if deploy_usdt < MIN_ORDER_USDT:
                return
            size_base = deploy_usdt / price
            target_price = price * (1 + TAKE_PROFIT_PCT)
            stop_loss = price * (1 - STOP_LOSS_PCT) if STOP_LOSS_PCT > 0 else 0.0
            self.wallet.open_position(symbol, price, size_base, deploy_usdt, target_price, stop_loss)

    def start(self):
        streams = [f"{s.lower()}@ticker" for s in self.symbols]
        url = f"wss://stream.binance.com:9443/stream?streams={'/'.join(streams)}"
        ws = websocket.WebSocketApp(url, on_message=self.on_message)
        ws_thread = Thread(target=ws.run_forever)
        ws_thread.daemon = True
        ws_thread.start()
        logger.info("Websocket started for %d pairs", len(self.symbols))
        try:
            while True:
                time.sleep(10)
                self.wallet.save_positions()
        except KeyboardInterrupt:
            logger.info("Shutting down...")
            self.wallet.save_positions()

# -----------------------------
# Main
# -----------------------------

def main():
    exchange_class = getattr(ccxt, EXCHANGE_ID)
    exchange = exchange_class({'enableRateLimit': True})
    symbols = [s for s in exchange.load_markets() if s.endswith('/USDT')][:MAX_PAIRS]

    wallet = PaperWallet(10000.0)
    bot = VWAPBotWS(wallet, symbols)
    bot.fetch_initial_data(exchange)
    bot.start()

if __name__ == '__main__':
    main()
