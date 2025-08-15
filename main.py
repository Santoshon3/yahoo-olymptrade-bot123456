from fastapi import FastAPI
import asyncio
import yfinance as yf
import pandas as pd
import numpy as np
import httpx
from contextlib import asynccontextmanager

BOT_TOKEN = "7631070661:AAGmQLtV8DZIq2wUQPAaAvp_YLODwjQqgR4"
CHAT_ID = 5542748243

SYMBOL = "EURUSD=X"
INTERVAL = "1m"
EMA_FAST = 9
EMA_SLOW = 21
RSI_PERIOD = 14
RSI_OVERBOUGHT = 70
RSI_OVERSOLD = 30
POLL_SECS = 30

def ema(series, period):
    return series.ewm(span=period, adjust=False).mean()

def rsi(series, period):
    delta = series.diff()
    gain = (delta.where(delta > 0, 0)).ewm(span=period, adjust=False).mean()
    loss = (-delta.where(delta < 0, 0)).ewm(span=period, adjust=False).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

def fetch_data():
    df = yf.download(SYMBOL, period="2d", interval=INTERVAL, progress=False)
    if df.empty:
        return None
    df = df.rename(columns=str.lower)
    df["ema_fast"] = ema(df.close, EMA_FAST)
    df["ema_slow"] = ema(df.close, EMA_SLOW)
    df["rsi"] = rsi(df.close, RSI_PERIOD)
    return df.dropna()

def generate_signal(df):
    if df is None or len(df) < max(EMA_SLOW, RSI_PERIOD) + 2:
        return None
    prev = df.iloc[-3]
    last = df.iloc[-2]

    cross_up = prev.close <= prev.ema_slow and last.close > last.ema_slow
    cross_dn = prev.close >= prev.ema_slow and last.close < last.ema_slow
    rsi_up = prev.rsi < RSI_OVERSOLD and last.rsi > RSI_OVERSOLD
    rsi_dn = prev.rsi > RSI_OVERBOUGHT and last.rsi < RSI_OVERBOUGHT

    if cross_up and rsi_up:
        return f"📈 BUY Signal for {SYMBOL} — Price: {last.close}"
    if cross_dn and rsi_dn:
        return f"📉 SELL Signal for {SYMBOL} — Price: {last.close}"
    return None

async def send_telegram(message):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {"chat_id": CHAT_ID, "text": message}
    async with httpx.AsyncClient() as client:
        await client.post(url, json=payload)

async def signal_loop():
    while True:
        try:
            df = fetch_data()
            signal = generate_signal(df)
            if signal:
                print(signal)
                await send_telegram(signal)
        except Exception as e:
            print("Error in signal loop:", e)
        await asyncio.sleep(POLL_SECS)

@asynccontextmanager
async def lifespan(app: FastAPI):
    asyncio.create_task(signal_loop())
    yield

app = FastAPI(lifespan=lifespan)

@app.get("/")
async def root():
    return {"status": "Bot running", "symbol": SYMBOL}
