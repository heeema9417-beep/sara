import os
import time
import threading
import requests
import pandas as pd
import ta
from flask import Flask
from dotenv import load_dotenv

# === ✅ Load .env manually (full path for local) ===
env_path = r"C:\Users\heeem\OneDrive\Desktop\project 1\.env"
print(f"🔍 Loading env file from: {env_path}")

if not os.path.exists(env_path):
    print("⚠️ .env file not found, skipping (Render uses environment variables).")
else:
    load_dotenv(dotenv_path=env_path)

# === Environment Variables ===
CMC_API_KEY = os.getenv("CMC_API_KEY")
BOT_TOKEN = os.getenv("BOT_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")

print("✅ Loaded values:")
print("CMC_API_KEY =", CMC_API_KEY)
print("BOT_TOKEN =", BOT_TOKEN)
print("CHAT_ID =", CHAT_ID)

if not all([CMC_API_KEY, BOT_TOKEN, CHAT_ID]):
    print("⚠️ Missing one or more environment variables (CMC_API_KEY, BOT_TOKEN, CHAT_ID)")

try:
    CHAT_ID = int(CHAT_ID)
except Exception:
    pass

# === Flask app ===
app = Flask(__name__)

@app.route("/")
def home():
    return "✅ Bot is running and monitoring Bollinger Bands."

# === Telegram Helper ===
def send_telegram_message(bot_token, chat_id, message):
    """إرسال رسالة إلى تليجرام"""
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = {"chat_id": chat_id, "text": message}
    try:
        r = requests.post(url, data=payload, timeout=10)
        r.raise_for_status()
        print(f"📩 Sent alert: {message}")
    except Exception as e:
        print("⚠️ Telegram send error:", e)

# === CoinMarketCap API ===
def get_top_symbols():
    url = "https://pro-api.coinmarketcap.com/v1/cryptocurrency/listings/latest"
    headers = {"X-CMC_PRO_API_KEY": CMC_API_KEY}
    params = {"start": "1", "limit": "25", "convert": "USD"}
    try:
        resp = requests.get(url, headers=headers, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        return [coin["symbol"] for coin in data.get("data", [])]
    except Exception as e:
        print("⚠️ Error getting symbols from CMC:", e)
        return []

# === Binance symbols ===
def get_all_binance_symbols():
    try:
        url = "https://api.binance.com/api/v3/exchangeInfo"
        data = requests.get(url, timeout=20).json()
        symbols = {s["symbol"] for s in data["symbols"]}
        print(f"✅ Loaded {len(symbols)} Binance pairs.")
        return symbols
    except Exception as e:
        print("⚠️ Error loading Binance symbols:", e)
        return set()

# === Binance candles ===
def get_klines(symbol, interval="15m", limit=50):
    url = "https://api.binance.com/api/v3/klines"
    params = {"symbol": symbol + "USDT", "interval": interval, "limit": limit}
    r = requests.get(url, params=params, timeout=15)
    r.raise_for_status()
    return r.json()

# === Bollinger Bands check ===
def check_bollinger_break(data):
    if not data or len(data) < 20:
        return False
    df = pd.DataFrame(
        data,
        columns=[
            "timestamp", "open", "high", "low", "close", "volume",
            "_1", "_2", "_3", "_4", "_5", "_6"
        ]
    )
    df["close"] = df["close"].astype(float)
    df["bb_bbm"] = ta.volatility.bollinger_mavg(df["close"], window=20)
    df["bb_bbh"] = ta.volatility.bollinger_hband(df["close"], window=20)
    df["bb_bbl"] = ta.volatility.bollinger_lband(df["close"], window=20)
    df.dropna(inplace=True)
    if df.empty:
        return False
    last_close = df["close"].iloc[-1]
    last_lower = df["bb_bbl"].iloc[-1]
    return last_close < last_lower

# === Main monitoring loop ===
def run_check_loop():
    print("🚀 Starting monitoring loop...")
    binance_symbols = get_all_binance_symbols()

    while True:
        try:
            print("🔄 New scan started...")
            top_symbols = get_top_symbols()
            if not top_symbols:
                print("⚠️ No symbols received from CMC.")
                time.sleep(60)
                continue

            valid = [s for s in top_symbols if s + "USDT" in binance_symbols]
            print(f"✅ Valid symbols on Binance: {valid}")

            for sym in valid:
                try:
                    data = get_klines(sym)
                    if check_bollinger_break(data):
                        msg = f"🔻 {sym} closed below Bollinger lower band (15m)."
                        send_telegram_message(BOT_TOKEN, CHAT_ID, msg)
                        time.sleep(2)
                except Exception as e:
                    print(f"⚠️ Error processing {sym}: {e}")

        except Exception as e:
            print("⚠️ General loop error:", e)

        print("🕒 Waiting 15 minutes for next scan...")
        time.sleep(900)  # 15 minutes

# === Background thread for monitoring ===
def start_background_thread():
    t = threading.Thread(target=run_check_loop, daemon=True)
    t.start()

# === 🧪 Test Telegram Route ===
@app.route("/test-telegram")
def test_telegram():
    """رابط اختبار إرسال رسالة إلى تليجرام"""
    try:
        url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
        payload = {"chat_id": CHAT_ID, "text": "🚀 اختبار إشعار من السيرفر على Render — كل شيء يعمل بنجاح ✅"}
        r = requests.post(url, data=payload, timeout=10)
        r.raise_for_status()
        return f"✅ تمت عملية الإرسال بنجاح: {r.json()}"
    except Exception as e:
        return f"❌ حدث خطأ أثناء الإرسال إلى تليجرام: {e}"

# === Entry point ===
if __name__ == "__main__":
    start_background_thread()
    port = int(os.getenv("PORT", 5000))  # Render uses PORT, default to 5000 locally
    app.run(host="0.0.0.0", port=port)
