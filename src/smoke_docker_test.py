#!/usr/bin/env python3
"""Smoke test for Docker: same HTTP endpoints as crypto_alerts_v2 (no GUI)."""
import sys

import requests

COINGECKO_API = "https://api.coingecko.com/api/v3"
COINBASE_API = "https://api.coinbase.com/v2"
COINGECKO_BTC_URL = (
    f"{COINGECKO_API}/simple/price"
    "?ids=bitcoin&vs_currencies=eur&include_24hr_change=true"
)
COINBASE_BTC_EUR_SPOT_URL = f"{COINBASE_API}/prices/BTC-EUR/spot"

COINGECKO_TIMEOUT_S = 20
COINBASE_TIMEOUT_S = 15


def _http_session() -> requests.Session:
    session = requests.Session()
    session.headers.update({"Accept": "application/json"})
    return session


def _probe_coingecko(session: requests.Session) -> bool:
    try:
        response = session.get(COINGECKO_BTC_URL, timeout=COINGECKO_TIMEOUT_S)
        response.raise_for_status()
        data = response.json()
        eur = data.get("bitcoin", {}).get("eur")
        if eur is not None:
            print(f"CoinGecko OK - BTC ~ {eur:,.2f} EUR")
            return True
        print("CoinGecko: réponse inattendue", data)
    except Exception as e:
        print(f"CoinGecko: {e}")
    return False


def _probe_coinbase(session: requests.Session) -> bool:
    try:
        response = session.get(COINBASE_BTC_EUR_SPOT_URL, timeout=COINBASE_TIMEOUT_S)
        response.raise_for_status()
        amount = float(response.json()["data"]["amount"])
        print(f"Coinbase OK - BTC-EUR spot ~ {amount:,.2f} EUR")
        return True
    except Exception as e:
        print(f"Coinbase: {e}")
    return False


def main() -> int:
    session = _http_session()
    coingecko_ok = _probe_coingecko(session)
    coinbase_ok = _probe_coinbase(session)
    ok = coingecko_ok or coinbase_ok

    if not ok:
        print("Echec: aucune source de prix disponible.", file=sys.stderr)
        return 1
    print("Smoke test réussi.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
