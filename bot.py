import os
import time
import threading
import requests
import base58
from solana.rpc.api import Client
from solders.keypair import Keypair
from datetime import datetime

# ====== CONFIG ======
RPC_URL = "https://api.mainnet-beta.solana.com"  # default Solana RPC[web:134]
capital = 20  # your starting capital in USD (your Phantom has about $20)


# ====== LOAD PRIVATE KEY FROM ENV (DO NOT HARD-CODE IT) ======
# You must set PHANTOM_PK in the terminal before running:
# export PHANTOM_PK='your-base58-private-key-here'
PRIVATE_KEY_STR = os.getenv("PHANTOM_PK")
if not PRIVATE_KEY_STR:
    raise ValueError(
        "PHANTOM_PK environment variable not set. "
        "In Codespaces terminal run: export PHANTOM_PK='your-private-key-here'"
    )

PRIVATE_KEY = base58.b58decode(PRIVATE_KEY_STR)
wallet = Keypair.from_bytes(PRIVATE_KEY)
client = Client(RPC_URL)

trade_count, wins = 0, 0

print("🚀 Solana meme arb bot starting...")
print("Wallet address:", wallet.pubkey())


def strict_filter(pair_data):
    """
    Safety filters using Dexscreener data.
    Tries to avoid rugs / dead coins using liquidity, volume, and trade counts.[web:122]
    """
    liq_usd = pair_data.get("liquidity", {}).get("usd", 0)
    vol_24h = pair_data.get("volume", {}).get("h24", 0)
    txns_24h = pair_data.get("txns", {}).get("h24", {}).get("buys", 0) + \
               pair_data.get("txns", {}).get("h24", {}).get("sells", 0)
    price_change_24h = abs(pair_data.get("priceChange", {}).get("h24", 0))

    return (
        liq_usd > 5000      # at least $5k liquidity[web:110]
        and vol_24h > 50000 # at least $50k 24h volume[web:110]
        and txns_24h > 100  # at least 100 trades in 24h[web:110]
        and price_change_24h < 500  # avoid insane +1000% spikes
    )


def get_mock_spread_prices(token_address: str):
    """
    Placeholder for getting prices from multiple DEX routes.
    Right now just returns a fake small spread (~0.8%).
    Later you can replace this with real Jupiter/Raydium quotes.[web:180]
    """
    return [1.0, 1.008, 0.992]  # about 0.8% spread


def scan_memes():
    global trade_count, wins
    while True:
        try:
            # Get top Solana pairs from Dexscreener (public API)[web:122][web:124]
            resp = requests.get(
                "https://api.dexscreener.com/latest/dex/pairs/solana?limit=500",
                timeout=5
            )
            data = resp.json()
            pairs = data.get("pairs", [])

            for pair in pairs:
                base = pair.get("baseToken", {})
                token_address = base.get("address", "")
                symbol = base.get("symbol", "UNK")

                if not token_address:
                    continue

                # Apply safety filter
                if not strict_filter(pair):
                    continue

                prices = get_mock_spread_prices(token_address)
                if len(prices) < 2:
                    continue

                spread_pct = (max(prices) - min(prices)) / min(prices) * 100

                # Require at least ~0.8% spread
                if spread_pct > 0.8:
                    # For $20 capital, use max $2/trade (10%)
                    trade_size_usd = min(capital * 0.1, 2)
                    liq_usd = pair.get("liquidity", {}).get("usd", 0)
                    vol_24h = pair.get("volume", {}).get("h24", 0)

                    print(
                        f"✅ {symbol} | Spread: {spread_pct:.2f}% | "
                        f"Liq: ${liq_usd:,.0f} | Vol24h: ${vol_24h:,.0f} | "
                        f"Size: ${trade_size_usd:.2f}"
                    )
                    trade_count += 1
                    wins += 1  # paper mode: count all filtered signals as 'wins'

        except Exception as e:
            print("Scan error:", e)

        time.sleep(0.17)  # ~360 cycles/hour


def dashboard():
    while True:
        try:
            balance_lamports = client.get_balance(wallet.pubkey())["result"]["value"]
            balance_sol = balance_lamports / 1e9
            # Rough SOL price x100; adjust if you want closer USD estimate
            approx_usd = balance_sol * 100  

            win_rate = (wins / trade_count * 100) if trade_count else 0

            print(
                f"[{datetime.now().strftime('%H:%M:%S')}] "
                f"Balance: {balance_sol:.4f} SOL (~${approx_usd:.2f}) | "
                f"Signals: {trade_count} | Paper WinRate: {win_rate:.1f}%"
            )
        except Exception as e:
            print("Dashboard error:", e)

        time.sleep(60)


if __name__ == "__main__":
    t = threading.Thread(target=scan_memes, daemon=True)
    t.start()
    dashboard()