
import streamlit as st
import requests
import pandas as pd
import numpy as np
from datetime import datetime

st.set_page_config(page_title="Kripto Botu", page_icon="₿", layout="wide")

COINS = {
    "BTC": "bitcoin",
    "ETH": "ethereum",
    "SOL": "solana",
    "AVAX": "avalanche-2"
}

st.title("🤖 Akıllı Kripto İşlem Botu")
st.caption("Sanal işlem sistemi | Türkçe | TRY")

if "balance" not in st.session_state:
    st.session_state.balance = 5000.0
if "positions" not in st.session_state:
    st.session_state.positions = {}
if "history" not in st.session_state:
    st.session_state.history = []

@st.cache_data(ttl=60)
def get_prices():
    url = "https://api.coingecko.com/api/v3/simple/price"
    params = {
        "ids": ",".join(COINS.values()),
        "vs_currencies": "try",
        "include_24hr_change": "true"
    }
    response = requests.get(url, params=params, timeout=15)
    response.raise_for_status()
    data = response.json()
    result = {}
    for symbol, coin_id in COINS.items():
        result[symbol] = {
            "price": data[coin_id]["try"],
            "change": data[coin_id].get("try_24h_change", 0)
        }
    return result
def get_signal(symbol):
    try:
        coin_id = COINS[symbol]

        url = f"https://api.coingecko.com/api/v3/coins/{coin_id}/market_chart"

        params = {
            "vs_currency": "try",
            "days": "30",
            "interval": "daily"
        }

        response = requests.get(url, params=params, timeout=20)
        response.raise_for_status()

        data = response.json()
        prices = [item[1] for item in data["prices"]]

        df = pd.DataFrame(prices, columns=["price"])

        df["EMA20"] = df["price"].ewm(
            span=20, adjust=False
        ).mean()

        delta = df["price"].diff()

        gain = delta.clip(lower=0)
        loss = -delta.clip(upper=0)

        avg_gain = gain.ewm(
            alpha=1/14, adjust=False
        ).mean()

        avg_loss = loss.ewm(
            alpha=1/14, adjust=False
        ).mean()

        rs = avg_gain / avg_loss.replace(0, np.nan)
        rsi = 100 - (100 / (1 + rs))

        last_price = df["price"].iloc[-1]
        last_ema = df["EMA20"].iloc[-1]
        last_rsi = rsi.iloc[-1]

        if pd.isna(last_rsi):
            return "BEKLE", 0

        if last_rsi < 30 and last_price > last_ema:
            signal = "AL"

        elif last_rsi > 70:
            signal = "SAT"

        else:
            signal = "BEKLE"

        return signal, round(float(last_rsi), 1)

    except Exception as e:
        print("Sinyal hatası:", e)
        return "BEKLE", 0


def close_position(symbol, price, reason):
    position = st.session_state.positions.pop(symbol)
    proceeds = position["qty"] * price
    cost = position["cost"]
    profit = proceeds - cost
    st.session_state.balance += proceeds
    st.session_state.history.append({
        "Coin": symbol,
        "Alış": round(position["entry"], 2),
        "Satış": round(price, 2),
        "Kâr/Zarar": round(profit, 2),
        "Sebep": reason,
        "Zaman": datetime.now().strftime("%d.%m.%Y %H:%M")
    })

st.sidebar.header("⚙️ Bot Ayarları")
auto = st.sidebar.toggle("Otomatik sanal işlem", value=False)
st.sidebar.write("Başlangıç sermayesi: 5.000 TL")
st.sidebar.write("İşlem başına: Bakiyenin %20'si")
st.sidebar.write("Zarar durdur: %2")
st.sidebar.write("Kâr al: %4")
st.sidebar.write("Gerçek para kullanılmaz.")

if st.button("🔄 Fiyatları Yenile"):
    get_prices.clear()
    get_signal.clear()

try:
    prices = get_prices()
except Exception as e:
    st.error("Fiyat bilgisi alınamadı. Biraz sonra tekrar dene.")
    st.stop()

signals = {}
for symbol in COINS:
    try:
        signals[symbol] = get_signal(symbol)
    except Exception:
        signals[symbol] = ("BEKLE", 0)

# Otomatik sanal alım ve satım
for symbol, info in prices.items():
    price = info["price"]
    signal, rsi = signals[symbol]

    if symbol in st.session_state.positions:
        pos = st.session_state.positions[symbol]
        change = (price / pos["entry"] - 1) * 100

        if change <= -2:
            close_position(symbol, price, "Zarar durdur")
        elif change >= 4:
            close_position(symbol, price, "Kâr al")
        elif signal == "SAT":
            close_position(symbol, price, "Satış sinyali")

    elif auto and signal == "AL":
        if len(st.session_state.positions) < 4:
            amount = min(
                st.session_state.balance * 0.20,
                st.session_state.balance
            )
            if amount >= 10:
                qty = amount / price
                st.session_state.balance -= amount
                st.session_state.positions[symbol] = {
                    "entry": price,
                    "qty": qty,
                    "cost": amount
                }

# Portföy
open_value = sum(
    pos["qty"] * prices[symbol]["price"]
    for symbol, pos in st.session_state.positions.items()
)
equity = st.session_state.balance + open_value

c1, c2, c3 = st.columns(3)
c1.metric("Toplam Portföy", f"{equity:,.2f} TL")
c2.metric("Kullanılabilir Bakiye", f"{st.session_state.balance:,.2f} TL")
c3.metric("Açık Pozisyon", len(st.session_state.positions))

st.divider()
st.subheader("📊 Canlı Coin Takibi")

rows = []
for symbol, info in prices.items():
    signal, rsi = signals[symbol]
    rows.append({
        "Coin": symbol,
        "Fiyat (TL)": round(info["price"], 2),
        "24 Saat (%)": round(info["change"], 2),
        "RSI": rsi,
        "Sinyal": signal
    })
st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

st.caption("Teknik sinyaller 1 saatlik EMA20 ve RSI14 göstergeleriyle hesaplanır.")

st.divider()
st.subheader("📌 Açık Pozisyonlar")

if st.session_state.positions:
    for symbol, pos in list(st.session_state.positions.items()):
        price = prices[symbol]["price"]
        pnl = (price - pos["entry"]) * pos["qty"]
        a, b, c = st.columns(3)
        a.write(f"**{symbol}**")
        b.write(f"Değer: {pos['qty'] * price:,.2f} TL")
        c.metric("Kâr / Zarar", f"{pnl:+,.2f} TL")
        if st.button(f"{symbol} Pozisyonunu Kapat", key="close_" + symbol):
            close_position(symbol, price, "Manuel satış")
            st.rerun()
else:
    st.info("Henüz açık pozisyon yok.")

st.divider()
st.subheader("📜 İşlem Geçmişi")
if st.session_state.history:
    st.dataframe(
        pd.DataFrame(st.session_state.history),
        use_container_width=True,
        hide_index=True
    )
else:
    st.info("Henüz işlem yapılmadı.")

st.caption("⚠️ Bu uygulama eğitim ve sanal işlem amaçlıdır. Gerçek emir göndermez. Yatırım tavsiyesi değildir.")
