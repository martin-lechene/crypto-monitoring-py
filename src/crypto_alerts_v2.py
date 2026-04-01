#!/usr/bin/env python3
"""
╔═══════════════════════════════════════════════════════════════╗
║            CRYPTO PRICE ALERT v2 - FULL EDITION              ║
║  GUI + Graphiques + Portfolio + Multi-Timeframes + Actions   ║
╚═══════════════════════════════════════════════════════════════╝

Features:
  - Interface graphique complete (tkinter)
  - Prix live multi-timeframes: 24h, 1s, 1m, 3m, 6m, 1an
  - Graphiques de prix integres (matplotlib)
  - Alertes prix + variation % + multi-targets
  - Portfolio tracker: P&L par transaction + total
  - Import transactions (CSV / saisie manuelle)
  - Actions rapides: signaux, notes, buy/sell
  - Notifications Windows + son personnalise
  - Historique complet des alertes
  - Double source: CoinGecko + Coinbase (fallback)
  - Sauvegarde auto (JSON)

Usage:
  pip install -r requirements.txt
  python src/crypto_alerts_v2.py
"""

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import threading
import json
import csv
import time
import os
import sys
import winsound
from datetime import datetime, timedelta
from pathlib import Path
from io import BytesIO
import uuid

# ─── AUTO-INSTALL DEPS ──────────────────────────────────────────────────────

def ensure_package(pkg, import_name=None):
    try:
        __import__(import_name or pkg)
    except ImportError:
        print(f"Installation de {pkg}...")
        os.system(f'"{sys.executable}" -m pip install {pkg}')

ensure_package("requests")
ensure_package("plyer")
ensure_package("matplotlib")
ensure_package("Pillow", "PIL")

import requests
from plyer import notification
import matplotlib
matplotlib.use("TkAgg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
import matplotlib.dates as mdates
from PIL import Image, ImageTk


# ─── CONFIG ──────────────────────────────────────────────────────────────────

APP_TITLE = "Crypto Alerts v2"
ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
DATA_FILE = DATA_DIR / "data_alerts.json"
HISTORY_FILE = DATA_DIR / "data_history.json"
PORTFOLIO_FILE = DATA_DIR / "data_portfolio.json"
ACTIONS_FILE = DATA_DIR / "data_actions.json"
CHECK_INTERVAL = 30
COINGECKO_API = "https://api.coingecko.com/api/v3"
COINBASE_API = "https://api.coinbase.com/v2"

SUPPORTED_CRYPTOS = {
    "bitcoin":       {"symbol": "BTC",   "coinbase": "BTC-EUR"},
    "ethereum":      {"symbol": "ETH",   "coinbase": "ETH-EUR"},
    "solana":        {"symbol": "SOL",   "coinbase": "SOL-EUR"},
    "ripple":        {"symbol": "XRP",   "coinbase": "XRP-EUR"},
    "binancecoin":   {"symbol": "BNB",   "coinbase": "BNB-EUR"},
    "dogecoin":      {"symbol": "DOGE",  "coinbase": "DOGE-EUR"},
    "cardano":       {"symbol": "ADA",   "coinbase": "ADA-EUR"},
    "polkadot":      {"symbol": "DOT",   "coinbase": "DOT-EUR"},
    "chainlink":     {"symbol": "LINK",  "coinbase": "LINK-EUR"},
    "avalanche-2":   {"symbol": "AVAX",  "coinbase": "AVAX-EUR"},
    "tron":          {"symbol": "TRX",   "coinbase": "TRX-EUR"},
    "polygon":       {"symbol": "MATIC", "coinbase": "MATIC-EUR"},
    "litecoin":      {"symbol": "LTC",   "coinbase": "LTC-EUR"},
    "uniswap":       {"symbol": "UNI",   "coinbase": "UNI-EUR"},
    "stellar":       {"symbol": "XLM",   "coinbase": "XLM-EUR"},
    "near":          {"symbol": "NEAR",  "coinbase": "NEAR-EUR"},
    "aptos":         {"symbol": "APT",   "coinbase": "APT-EUR"},
    "sui":           {"symbol": "SUI",   "coinbase": "SUI-EUR"},
    "pepe":          {"symbol": "PEPE",  "coinbase": "PEPE-EUR"},
    "shiba-inu":     {"symbol": "SHIB",  "coinbase": "SHIB-EUR"},
}

C = {
    "bg": "#0d1117", "card": "#161b22", "border": "#30363d",
    "text": "#e6edf3", "muted": "#8b949e", "green": "#3fb950",
    "red": "#f85149", "yellow": "#d29922", "blue": "#58a6ff",
    "purple": "#bc8cff", "orange": "#f0883e", "entry": "#21262d",
}


# ═══════════════════════════════════════════════════════════════════════════
#  PRICE FETCHER (multi-timeframe)
# ═══════════════════════════════════════════════════════════════════════════

class PriceFetcher:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({"Accept": "application/json"})
        self.last_prices = {}
        self.price_history_cache = {}  # key: (crypto_id, days) -> [(ts, price)]

    def fetch_coingecko(self, crypto_ids: list) -> dict:
        try:
            ids_str = ",".join(crypto_ids)
            url = (f"{COINGECKO_API}/simple/price?ids={ids_str}"
                   f"&vs_currencies=eur"
                   f"&include_24hr_change=true"
                   f"&include_7d_change=true"
                   f"&include_30d_change=true")
            resp = self.session.get(url, timeout=15)
            resp.raise_for_status()
            data = resp.json()
            result = {}
            for cid in crypto_ids:
                if cid in data:
                    result[cid] = {
                        "price": data[cid].get("eur", 0),
                        "change_24h": data[cid].get("eur_24h_change", 0),
                        "source": "CoinGecko",
                    }
            return result
        except Exception as e:
            print(f"[CoinGecko] {e}")
            return {}

    def fetch_coinbase(self, crypto_id: str) -> dict:
        try:
            info = SUPPORTED_CRYPTOS.get(crypto_id)
            if not info:
                return {}
            url = f"{COINBASE_API}/prices/{info['coinbase']}/spot"
            resp = self.session.get(url, timeout=10)
            resp.raise_for_status()
            price = float(resp.json()["data"]["amount"])
            return {crypto_id: {"price": price, "change_24h": 0, "source": "Coinbase"}}
        except Exception as e:
            print(f"[Coinbase] {e}")
            return {}

    def get_prices(self, crypto_ids: list) -> dict:
        prices = self.fetch_coingecko(crypto_ids)
        for cid in crypto_ids:
            if cid not in prices:
                prices.update(self.fetch_coinbase(cid))
        self.last_prices = prices
        return prices

    def get_market_chart(self, crypto_id: str, days: int) -> list:
        """Returns [(timestamp, price), ...] for charting."""
        cache_key = (crypto_id, days)
        now = time.time()
        # Cache 5 min
        if cache_key in self.price_history_cache:
            cached_time, cached_data = self.price_history_cache[cache_key]
            if now - cached_time < 300:
                return cached_data
        try:
            url = f"{COINGECKO_API}/coins/{crypto_id}/market_chart?vs_currency=eur&days={days}"
            resp = self.session.get(url, timeout=20)
            resp.raise_for_status()
            data = resp.json().get("prices", [])
            points = [(datetime.fromtimestamp(p[0] / 1000), p[1]) for p in data]
            self.price_history_cache[cache_key] = (now, points)
            return points
        except Exception as e:
            print(f"[Chart] {e}")
            return []

    def get_multi_timeframe(self, crypto_id: str) -> dict:
        """Get % change across multiple timeframes via market_chart."""
        result = {}
        timeframes = {"24h": 1, "7j": 7, "30j": 30, "90j": 90, "180j": 180, "1an": 365}
        for label, days in timeframes.items():
            try:
                points = self.get_market_chart(crypto_id, days)
                if len(points) >= 2:
                    old_price = points[0][1]
                    new_price = points[-1][1]
                    if old_price > 0:
                        result[label] = ((new_price - old_price) / old_price) * 100
                    else:
                        result[label] = 0
                else:
                    result[label] = None
            except Exception:
                result[label] = None
        return result


# ═══════════════════════════════════════════════════════════════════════════
#  ALERT MANAGER
# ═══════════════════════════════════════════════════════════════════════════

class AlertManager:
    def __init__(self):
        self.alerts = []
        self.history = []
        self.next_id = 1
        self.load()
        self.load_history()

    def add_alert(self, **kwargs) -> dict:
        alert = {
            "id": self.next_id,
            "crypto_id": kwargs.get("crypto_id"),
            "symbol": SUPPORTED_CRYPTOS.get(kwargs.get("crypto_id"), {}).get("symbol", "?"),
            "alert_type": kwargs.get("alert_type", "price"),
            "direction": kwargs.get("direction", "above"),
            "value": kwargs.get("value", 0),
            "sound_file": kwargs.get("sound_file", ""),
            "repeat": kwargs.get("repeat", False),
            "variation_minutes": kwargs.get("variation_minutes", 60),
            "active": True,
            "triggered_count": 0,
            "created_at": datetime.now().isoformat(),
        }
        self.alerts.append(alert)
        self.next_id += 1
        self.save()
        return alert

    def remove_alert(self, alert_id: int):
        self.alerts = [a for a in self.alerts if a["id"] != alert_id]
        self.save()

    def toggle_alert(self, alert_id: int):
        for a in self.alerts:
            if a["id"] == alert_id:
                a["active"] = not a["active"]
        self.save()

    def check_alerts(self, prices: dict) -> list:
        triggered = []
        for alert in self.alerts:
            if not alert["active"] or alert["crypto_id"] not in prices:
                continue
            current = prices[alert["crypto_id"]]["price"]
            fire = False
            if alert["alert_type"] == "price":
                if alert["direction"] == "above" and current >= alert["value"]:
                    fire = True
                elif alert["direction"] == "below" and current <= alert["value"]:
                    fire = True
            if fire:
                alert["triggered_count"] += 1
                record = {
                    "alert_id": alert["id"], "crypto": alert["symbol"],
                    "type": alert["alert_type"], "direction": alert["direction"],
                    "target": alert["value"], "actual_price": current,
                    "source": prices[alert["crypto_id"]].get("source", "?"),
                    "triggered_at": datetime.now().isoformat(),
                }
                self.history.append(record)
                triggered.append((alert, record))
                if not alert["repeat"]:
                    alert["active"] = False
        if triggered:
            self.save()
            self.save_history()
        return triggered

    def save(self):
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump({"next_id": self.next_id, "alerts": self.alerts}, f, indent=2, ensure_ascii=False)

    def load(self):
        if DATA_FILE.exists():
            try:
                data = json.loads(DATA_FILE.read_text("utf-8"))
                self.alerts = data.get("alerts", [])
                self.next_id = data.get("next_id", 1)
            except Exception:
                pass

    def save_history(self):
        with open(HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(self.history[-500:], f, indent=2, ensure_ascii=False)

    def load_history(self):
        if HISTORY_FILE.exists():
            try:
                self.history = json.loads(HISTORY_FILE.read_text("utf-8"))
            except Exception:
                pass


# ═══════════════════════════════════════════════════════════════════════════
#  PORTFOLIO MANAGER
# ═══════════════════════════════════════════════════════════════════════════

class PortfolioManager:
    """Track buy/sell transactions, compute P&L per trade and total."""

    def __init__(self):
        self.transactions = []
        self.load()

    def add_transaction(self, crypto_id: str, tx_type: str, quantity: float,
                        price_eur: float, date_str: str = "", notes: str = "",
                        fees: float = 0.0) -> dict:
        tx = {
            "id": str(uuid.uuid4())[:8],
            "crypto_id": crypto_id,
            "symbol": SUPPORTED_CRYPTOS.get(crypto_id, {}).get("symbol", "?"),
            "type": tx_type,  # "buy" or "sell"
            "quantity": quantity,
            "price_eur": price_eur,
            "total_eur": round(quantity * price_eur, 2),
            "fees": fees,
            "date": date_str or datetime.now().strftime("%Y-%m-%d %H:%M"),
            "notes": notes,
        }
        self.transactions.append(tx)
        self.save()
        return tx

    def remove_transaction(self, tx_id: str):
        self.transactions = [t for t in self.transactions if t["id"] != tx_id]
        self.save()

    def import_csv(self, filepath: str) -> int:
        """Import transactions from CSV.
        Expected columns: crypto_id, type, quantity, price_eur, date, fees, notes
        """
        count = 0
        with open(filepath, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                try:
                    self.add_transaction(
                        crypto_id=row.get("crypto_id", "").strip(),
                        tx_type=row.get("type", "buy").strip().lower(),
                        quantity=float(row.get("quantity", 0)),
                        price_eur=float(row.get("price_eur", 0)),
                        date_str=row.get("date", "").strip(),
                        fees=float(row.get("fees", 0)),
                        notes=row.get("notes", "").strip(),
                    )
                    count += 1
                except (ValueError, KeyError):
                    continue
        return count

    def get_portfolio_summary(self, current_prices: dict) -> dict:
        """Calculate P&L per crypto and total."""
        holdings = {}  # crypto_id -> {qty, total_cost, total_fees}
        for tx in self.transactions:
            cid = tx["crypto_id"]
            if cid not in holdings:
                holdings[cid] = {"qty": 0, "cost": 0, "fees": 0, "symbol": tx["symbol"]}
            if tx["type"] == "buy":
                holdings[cid]["qty"] += tx["quantity"]
                holdings[cid]["cost"] += tx["total_eur"]
                holdings[cid]["fees"] += tx.get("fees", 0)
            elif tx["type"] == "sell":
                holdings[cid]["qty"] -= tx["quantity"]
                holdings[cid]["cost"] -= tx["total_eur"]
                holdings[cid]["fees"] += tx.get("fees", 0)

        summary = {}
        total_invested = 0
        total_current = 0
        total_fees = 0

        for cid, h in holdings.items():
            current_price = 0
            if cid in current_prices:
                current_price = current_prices[cid]["price"]

            current_value = h["qty"] * current_price
            pnl = current_value - h["cost"]
            pnl_pct = (pnl / h["cost"] * 100) if h["cost"] != 0 else 0

            summary[cid] = {
                "symbol": h["symbol"],
                "quantity": round(h["qty"], 8),
                "avg_buy_price": round(h["cost"] / h["qty"], 4) if h["qty"] > 0 else 0,
                "total_invested": round(h["cost"], 2),
                "current_value": round(current_value, 2),
                "current_price": round(current_price, 4),
                "pnl_eur": round(pnl, 2),
                "pnl_pct": round(pnl_pct, 2),
                "fees": round(h["fees"], 2),
            }
            total_invested += h["cost"]
            total_current += current_value
            total_fees += h["fees"]

        return {
            "holdings": summary,
            "total_invested": round(total_invested, 2),
            "total_current_value": round(total_current, 2),
            "total_pnl_eur": round(total_current - total_invested, 2),
            "total_pnl_pct": round(((total_current - total_invested) / total_invested * 100) if total_invested != 0 else 0, 2),
            "total_fees": round(total_fees, 2),
        }

    def get_transaction_pnl(self, tx: dict, current_prices: dict) -> dict:
        """P&L for a single transaction."""
        cid = tx["crypto_id"]
        current_price = current_prices.get(cid, {}).get("price", 0)
        if tx["type"] == "buy":
            current_val = tx["quantity"] * current_price
            pnl = current_val - tx["total_eur"]
            pnl_pct = (pnl / tx["total_eur"] * 100) if tx["total_eur"] != 0 else 0
        else:
            pnl = tx["total_eur"] - (tx["quantity"] * current_price)
            pnl_pct = (pnl / tx["total_eur"] * 100) if tx["total_eur"] != 0 else 0
        return {"pnl_eur": round(pnl, 2), "pnl_pct": round(pnl_pct, 2)}

    def save(self):
        with open(PORTFOLIO_FILE, "w", encoding="utf-8") as f:
            json.dump(self.transactions, f, indent=2, ensure_ascii=False)

    def load(self):
        if PORTFOLIO_FILE.exists():
            try:
                self.transactions = json.loads(PORTFOLIO_FILE.read_text("utf-8"))
            except Exception:
                pass


# ═══════════════════════════════════════════════════════════════════════════
#  ACTIONS MANAGER
# ═══════════════════════════════════════════════════════════════════════════

class ActionsManager:
    """Notes, signaux buy/sell, watchlist."""

    def __init__(self):
        self.actions = []
        self.load()

    def add_action(self, crypto_id: str, action_type: str, note: str = "",
                   target_price: float = 0) -> dict:
        action = {
            "id": str(uuid.uuid4())[:8],
            "crypto_id": crypto_id,
            "symbol": SUPPORTED_CRYPTOS.get(crypto_id, {}).get("symbol", "?"),
            "action_type": action_type,  # "buy_signal", "sell_signal", "watch", "note"
            "note": note,
            "target_price": target_price,
            "created_at": datetime.now().isoformat(),
            "resolved": False,
        }
        self.actions.append(action)
        self.save()
        return action

    def resolve(self, action_id: str):
        for a in self.actions:
            if a["id"] == action_id:
                a["resolved"] = True
        self.save()

    def remove(self, action_id: str):
        self.actions = [a for a in self.actions if a["id"] != action_id]
        self.save()

    def save(self):
        with open(ACTIONS_FILE, "w", encoding="utf-8") as f:
            json.dump(self.actions, f, indent=2, ensure_ascii=False)

    def load(self):
        if ACTIONS_FILE.exists():
            try:
                self.actions = json.loads(ACTIONS_FILE.read_text("utf-8"))
            except Exception:
                pass


# ═══════════════════════════════════════════════════════════════════════════
#  NOTIFICATION ENGINE
# ═══════════════════════════════════════════════════════════════════════════

class Notifier:
    @staticmethod
    def send(title: str, message: str, sound_file: str = ""):
        try:
            notification.notify(title=title, message=message, app_name=APP_TITLE, timeout=10)
        except Exception as e:
            print(f"[Notif] {e}")
        try:
            if sound_file and os.path.exists(sound_file):
                winsound.PlaySound(sound_file, winsound.SND_FILENAME | winsound.SND_ASYNC)
            else:
                winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
        except Exception:
            pass


# ═══════════════════════════════════════════════════════════════════════════
#  HELPER: styled widgets
# ═══════════════════════════════════════════════════════════════════════════

def make_btn(parent, text, bg, command, fg="white", **kw):
    return tk.Button(parent, text=text, bg=bg, fg=fg, font=("Segoe UI", 10, "bold"),
                     relief="flat", padx=12, pady=4, cursor="hand2", activebackground=bg,
                     command=command, **kw)

def make_entry(parent, width=20, **kw):
    return tk.Entry(parent, width=width, bg=C["entry"], fg=C["text"],
                    insertbackground=C["text"], font=("Segoe UI", 10), relief="flat", **kw)

def make_label(parent, text, style="normal", **kw):
    fonts = {
        "normal": ("Segoe UI", 10), "title": ("Segoe UI", 18, "bold"),
        "header": ("Segoe UI", 13, "bold"), "small": ("Segoe UI", 9),
        "big": ("Segoe UI", 22, "bold"),
    }
    colors = {"normal": C["text"], "title": C["blue"], "header": C["text"],
              "small": C["muted"], "big": C["text"]}
    return tk.Label(parent, text=text, bg=parent["bg"] if hasattr(parent, "__getitem__") else C["bg"],
                    fg=colors.get(style, C["text"]), font=fonts.get(style, ("Segoe UI", 10)), **kw)


# ═══════════════════════════════════════════════════════════════════════════
#  MAIN GUI APPLICATION
# ═══════════════════════════════════════════════════════════════════════════

class CryptoAlertApp:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("1200x850")
        self.root.configure(bg=C["bg"])
        self.root.minsize(1000, 700)

        self.fetcher = PriceFetcher()
        self.manager = AlertManager()
        self.portfolio = PortfolioManager()
        self.actions = ActionsManager()
        self.notifier = Notifier()
        self.monitoring = False

        self.build_ui()
        self.root.after(500, self.refresh_prices)

    # ─── UI BUILD ────────────────────────────────────────────────────────

    def build_ui(self):
        # Top bar
        topbar = tk.Frame(self.root, bg=C["card"], height=56)
        topbar.pack(fill=tk.X)
        topbar.pack_propagate(False)

        tk.Label(topbar, text="  Crypto Alerts v2", bg=C["card"], fg=C["blue"],
                 font=("Segoe UI", 16, "bold")).pack(side=tk.LEFT, padx=10)

        self.status_lbl = tk.Label(topbar, text="  ARRETE  ", bg=C["red"], fg="white",
                                   font=("Segoe UI", 10, "bold"), padx=8)
        self.status_lbl.pack(side=tk.RIGHT, padx=10, pady=14)

        self.btn_monitor = make_btn(topbar, "Demarrer Monitoring", C["green"], self.toggle_monitoring)
        self.btn_monitor.pack(side=tk.RIGHT, pady=14)

        # Notebook
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TNotebook", background=C["bg"], borderwidth=0)
        style.configure("TNotebook.Tab", background=C["card"], foreground=C["text"],
                         padding=[14, 6], font=("Segoe UI", 10, "bold"))
        style.map("TNotebook.Tab", background=[("selected", C["blue"])],
                  foreground=[("selected", "white")])

        self.nb = ttk.Notebook(self.root)
        self.nb.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)

        # Tabs
        tabs = [
            ("Prix Live", self.build_tab_prices),
            ("Graphiques", self.build_tab_charts),
            ("Creer Alerte", self.build_tab_create_alert),
            ("Mes Alertes", self.build_tab_alerts),
            ("Portfolio", self.build_tab_portfolio),
            ("Transactions", self.build_tab_transactions),
            ("Actions", self.build_tab_actions),
            ("Historique", self.build_tab_history),
        ]
        for name, builder in tabs:
            frame = tk.Frame(self.nb, bg=C["bg"])
            self.nb.add(frame, text=f"  {name}  ")
            builder(frame)

    # ══════════════════════════════════════════════════════════════════════
    #  TAB 1: PRIX LIVE + MULTI-TIMEFRAME
    # ══════════════════════════════════════════════════════════════════════

    def build_tab_prices(self, parent):
        hdr = tk.Frame(parent, bg=C["bg"])
        hdr.pack(fill=tk.X, padx=8, pady=(10, 4))
        make_label(hdr, "Prix en temps reel (EUR) — Multi-Timeframes", "header").pack(side=tk.LEFT)
        make_btn(hdr, "Actualiser", C["blue"], self.refresh_prices).pack(side=tk.RIGHT)
        self.price_ts_label = make_label(hdr, "", "small")
        self.price_ts_label.pack(side=tk.RIGHT, padx=12)

        cols = ("crypto", "prix", "24h", "7j", "30j", "90j", "180j", "1an", "source")
        self.price_tree = ttk.Treeview(parent, columns=cols, show="headings", height=20)
        headers = {"crypto": "Crypto", "prix": "Prix (EUR)", "24h": "24h",
                   "7j": "7 jours", "30j": "30 jours", "90j": "3 mois",
                   "180j": "6 mois", "1an": "1 an", "source": "Source"}
        widths = {"crypto": 120, "prix": 130, "24h": 80, "7j": 80, "30j": 80,
                  "90j": 80, "180j": 80, "1an": 80, "source": 90}
        for col in cols:
            self.price_tree.heading(col, text=headers[col])
            self.price_tree.column(col, width=widths[col], anchor="center")
        self.price_tree.column("crypto", anchor="w")

        scroll = ttk.Scrollbar(parent, orient=tk.VERTICAL, command=self.price_tree.yview)
        self.price_tree.configure(yscrollcommand=scroll.set)
        self.price_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(8, 0), pady=4)
        scroll.pack(side=tk.RIGHT, fill=tk.Y, pady=4, padx=(0, 8))

        # Tag colors
        self.price_tree.tag_configure("pos", foreground=C["green"])
        self.price_tree.tag_configure("neg", foreground=C["red"])

    def refresh_prices(self):
        def _fetch():
            ids = list(SUPPORTED_CRYPTOS.keys())
            prices = self.fetcher.get_prices(ids)
            # Fetch multi-timeframe for first 10 (rate limit friendly)
            timeframes = {}
            for cid in list(SUPPORTED_CRYPTOS.keys())[:10]:
                try:
                    tf = self.fetcher.get_multi_timeframe(cid)
                    timeframes[cid] = tf
                    time.sleep(0.5)  # rate limit
                except Exception:
                    timeframes[cid] = {}
            self.root.after(0, lambda: self._update_price_tree(prices, timeframes))
        threading.Thread(target=_fetch, daemon=True).start()

    def _update_price_tree(self, prices, timeframes):
        for item in self.price_tree.get_children():
            self.price_tree.delete(item)

        for cid, info in SUPPORTED_CRYPTOS.items():
            if cid not in prices:
                continue
            p = prices[cid]
            price_str = f"{p['price']:,.6f}" if p['price'] < 0.01 else (
                f"{p['price']:,.4f}" if p['price'] < 1 else f"{p['price']:,.2f}")

            tf = timeframes.get(cid, {})
            def fmt_pct(val):
                if val is None:
                    return "..."
                return f"{val:+.1f}%"

            change_24h = p.get("change_24h", 0) or 0
            vals = (
                f" {info['symbol']}",
                price_str,
                f"{change_24h:+.1f}%",
                fmt_pct(tf.get("7j")),
                fmt_pct(tf.get("30j")),
                fmt_pct(tf.get("90j")),
                fmt_pct(tf.get("180j")),
                fmt_pct(tf.get("1an")),
                p.get("source", "?"),
            )
            tag = "pos" if change_24h >= 0 else "neg"
            self.price_tree.insert("", tk.END, values=vals, tags=(tag,))

        self.price_ts_label.config(text=f"MAJ: {datetime.now().strftime('%H:%M:%S')}")

    # ══════════════════════════════════════════════════════════════════════
    #  TAB 2: GRAPHIQUES
    # ══════════════════════════════════════════════════════════════════════

    def build_tab_charts(self, parent):
        ctrl = tk.Frame(parent, bg=C["bg"])
        ctrl.pack(fill=tk.X, padx=10, pady=10)

        make_label(ctrl, "Crypto:").pack(side=tk.LEFT, padx=(0, 6))
        self.chart_crypto_var = tk.StringVar()
        names = [f"{v['symbol']} ({k})" for k, v in SUPPORTED_CRYPTOS.items()]
        self.chart_combo = ttk.Combobox(ctrl, textvariable=self.chart_crypto_var,
                                        values=names, width=25, state="readonly")
        self.chart_combo.pack(side=tk.LEFT, padx=(0, 16))
        self.chart_combo.current(0)

        make_label(ctrl, "Periode:").pack(side=tk.LEFT, padx=(0, 6))
        self.chart_period_var = tk.StringVar(value="30")
        periods = [("24h", "1"), ("7j", "7"), ("1m", "30"), ("3m", "90"), ("6m", "180"), ("1an", "365")]
        for label, val in periods:
            tk.Radiobutton(ctrl, text=label, variable=self.chart_period_var, value=val,
                           bg=C["bg"], fg=C["text"], selectcolor=C["card"],
                           activebackground=C["bg"], activeforeground=C["blue"],
                           font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT, padx=3)

        make_btn(ctrl, "Afficher", C["blue"], self.draw_chart).pack(side=tk.LEFT, padx=12)

        # Chart area
        self.chart_frame = tk.Frame(parent, bg=C["bg"])
        self.chart_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))

        self.fig = Figure(figsize=(10, 5), facecolor=C["bg"])
        self.ax = self.fig.add_subplot(111)
        self.canvas = FigureCanvasTkAgg(self.fig, master=self.chart_frame)
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

    def draw_chart(self):
        crypto_id = None
        combo_val = self.chart_crypto_var.get()
        for k, v in SUPPORTED_CRYPTOS.items():
            if f"{v['symbol']} ({k})" == combo_val:
                crypto_id = k
                break
        if not crypto_id:
            return

        days = int(self.chart_period_var.get())
        symbol = SUPPORTED_CRYPTOS[crypto_id]["symbol"]

        def _fetch_and_draw():
            points = self.fetcher.get_market_chart(crypto_id, days)
            self.root.after(0, lambda: self._render_chart(points, symbol, days))

        threading.Thread(target=_fetch_and_draw, daemon=True).start()

    def _render_chart(self, points, symbol, days):
        self.ax.clear()

        if not points:
            self.ax.text(0.5, 0.5, "Pas de donnees disponibles", ha="center", va="center",
                         color=C["muted"], fontsize=14, transform=self.ax.transAxes)
            self.canvas.draw()
            return

        dates = [p[0] for p in points]
        prices = [p[1] for p in points]

        # Gradient fill
        color = C["green"] if prices[-1] >= prices[0] else C["red"]
        self.ax.plot(dates, prices, color=color, linewidth=1.8, alpha=0.9)
        self.ax.fill_between(dates, prices, min(prices), alpha=0.08, color=color)

        # Style
        self.ax.set_facecolor(C["bg"])
        self.ax.tick_params(colors=C["muted"], labelsize=8)
        self.ax.spines["top"].set_visible(False)
        self.ax.spines["right"].set_visible(False)
        self.ax.spines["bottom"].set_color(C["border"])
        self.ax.spines["left"].set_color(C["border"])
        self.ax.yaxis.label.set_color(C["muted"])
        self.ax.xaxis.label.set_color(C["muted"])

        period_map = {1: "24h", 7: "7 jours", 30: "1 mois", 90: "3 mois", 180: "6 mois", 365: "1 an"}
        pct_change = ((prices[-1] - prices[0]) / prices[0] * 100) if prices[0] != 0 else 0
        sign = "+" if pct_change >= 0 else ""
        self.ax.set_title(
            f"{symbol}  —  {period_map.get(days, f'{days}j')}  —  {sign}{pct_change:.2f}%",
            color=color, fontsize=13, fontweight="bold", pad=12)
        self.ax.set_ylabel("EUR", fontsize=9)

        # Date formatting
        if days <= 1:
            self.ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
        elif days <= 30:
            self.ax.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m"))
        else:
            self.ax.xaxis.set_major_formatter(mdates.DateFormatter("%m/%Y"))

        self.fig.autofmt_xdate()
        self.fig.tight_layout()
        self.canvas.draw()

    # ══════════════════════════════════════════════════════════════════════
    #  TAB 3: CREER ALERTE
    # ══════════════════════════════════════════════════════════════════════

    def build_tab_create_alert(self, parent):
        frame = tk.Frame(parent, bg=C["bg"])
        frame.pack(fill=tk.BOTH, expand=True, padx=30, pady=16)

        make_label(frame, "Nouvelle Alerte", "header").grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 16))

        # Crypto
        make_label(frame, "Crypto:").grid(row=1, column=0, sticky="w", pady=6)
        self.alert_crypto_var = tk.StringVar()
        names = [f"{v['symbol']} ({k})" for k, v in SUPPORTED_CRYPTOS.items()]
        ttk.Combobox(frame, textvariable=self.alert_crypto_var, values=names,
                     width=30, state="readonly").grid(row=1, column=1, columnspan=2, sticky="w", pady=6)

        # Type
        make_label(frame, "Type:").grid(row=2, column=0, sticky="w", pady=6)
        self.alert_type_var = tk.StringVar(value="price")
        tf = tk.Frame(frame, bg=C["bg"])
        tf.grid(row=2, column=1, columnspan=2, sticky="w", pady=6)
        for txt, val in [("Prix cible (EUR)", "price"), ("Variation %", "variation")]:
            tk.Radiobutton(tf, text=txt, variable=self.alert_type_var, value=val,
                           bg=C["bg"], fg=C["text"], selectcolor=C["card"],
                           activebackground=C["bg"], activeforeground=C["text"],
                           font=("Segoe UI", 10), command=self._on_alert_type).pack(side=tk.LEFT, padx=(0, 14))

        # Direction
        make_label(frame, "Direction:").grid(row=3, column=0, sticky="w", pady=6)
        self.alert_dir_var = tk.StringVar(value="above")
        df = tk.Frame(frame, bg=C["bg"])
        df.grid(row=3, column=1, columnspan=2, sticky="w", pady=6)
        tk.Radiobutton(df, text="Hausse (au-dessus)", variable=self.alert_dir_var, value="above",
                       bg=C["bg"], fg=C["green"], selectcolor=C["card"],
                       activebackground=C["bg"], font=("Segoe UI", 10)).pack(side=tk.LEFT, padx=(0, 14))
        tk.Radiobutton(df, text="Baisse (en-dessous)", variable=self.alert_dir_var, value="below",
                       bg=C["bg"], fg=C["red"], selectcolor=C["card"],
                       activebackground=C["bg"], font=("Segoe UI", 10)).pack(side=tk.LEFT)

        # Value
        make_label(frame, "Valeur cible:").grid(row=4, column=0, sticky="w", pady=6)
        self.alert_value_entry = make_entry(frame)
        self.alert_value_entry.grid(row=4, column=1, sticky="w", pady=6)
        self.alert_unit_lbl = make_label(frame, "EUR", "small")
        self.alert_unit_lbl.grid(row=4, column=2, sticky="w", padx=8)

        # Variation minutes
        self.alert_varmin_lbl = make_label(frame, "Sur (minutes):")
        self.alert_varmin_entry = make_entry(frame, width=10)
        self.alert_varmin_entry.insert(0, "60")

        # Sound
        make_label(frame, "Son (.wav):").grid(row=6, column=0, sticky="w", pady=6)
        sf = tk.Frame(frame, bg=C["bg"])
        sf.grid(row=6, column=1, columnspan=2, sticky="w", pady=6)
        self.alert_sound_entry = make_entry(sf, width=25)
        self.alert_sound_entry.pack(side=tk.LEFT)
        make_btn(sf, "...", C["border"], self._browse_sound).pack(side=tk.LEFT, padx=6)

        # Repeat
        self.alert_repeat_var = tk.BooleanVar(value=False)
        tk.Checkbutton(frame, text="Repeter (ne pas desactiver apres declenchement)",
                       variable=self.alert_repeat_var, bg=C["bg"], fg=C["text"],
                       selectcolor=C["card"], activebackground=C["bg"],
                       font=("Segoe UI", 10)).grid(row=7, column=0, columnspan=3, sticky="w", pady=10)

        make_btn(frame, "Creer l'alerte", C["green"], self._create_alert).grid(
            row=8, column=0, columnspan=3, sticky="w", pady=16)

    def _on_alert_type(self):
        if self.alert_type_var.get() == "variation":
            self.alert_unit_lbl.config(text="%")
            self.alert_varmin_lbl.grid(row=5, column=0, sticky="w", pady=6)
            self.alert_varmin_entry.grid(row=5, column=1, sticky="w", pady=6)
        else:
            self.alert_unit_lbl.config(text="EUR")
            self.alert_varmin_lbl.grid_forget()
            self.alert_varmin_entry.grid_forget()

    def _browse_sound(self):
        p = filedialog.askopenfilename(filetypes=[("WAV", "*.wav"), ("All", "*.*")])
        if p:
            self.alert_sound_entry.delete(0, tk.END)
            self.alert_sound_entry.insert(0, p)

    def _create_alert(self):
        combo = self.alert_crypto_var.get()
        cid = None
        for k, v in SUPPORTED_CRYPTOS.items():
            if f"{v['symbol']} ({k})" == combo:
                cid = k
                break
        if not cid:
            messagebox.showerror("Erreur", "Selectionne une crypto.")
            return
        try:
            value = float(self.alert_value_entry.get().replace(",", "."))
        except ValueError:
            messagebox.showerror("Erreur", "Valeur numerique invalide.")
            return
        var_min = 60
        if self.alert_type_var.get() == "variation":
            try:
                var_min = int(self.alert_varmin_entry.get())
            except ValueError:
                messagebox.showerror("Erreur", "Minutes invalides.")
                return

        a = self.manager.add_alert(
            crypto_id=cid, alert_type=self.alert_type_var.get(),
            direction=self.alert_dir_var.get(), value=value,
            sound_file=self.alert_sound_entry.get(),
            repeat=self.alert_repeat_var.get(), variation_minutes=var_min)
        messagebox.showinfo("OK", f"Alerte #{a['id']} creee pour {a['symbol']}")
        self.alert_value_entry.delete(0, tk.END)
        self._refresh_alerts_tree()

    # ══════════════════════════════════════════════════════════════════════
    #  TAB 4: MES ALERTES
    # ══════════════════════════════════════════════════════════════════════

    def build_tab_alerts(self, parent):
        hdr = tk.Frame(parent, bg=C["bg"])
        hdr.pack(fill=tk.X, padx=8, pady=(10, 4))
        make_label(hdr, "Mes Alertes", "header").pack(side=tk.LEFT)
        self.alerts_count_lbl = make_label(hdr, "", "small")
        self.alerts_count_lbl.pack(side=tk.LEFT, padx=12)

        cols = ("id", "crypto", "type", "dir", "cible", "status", "count")
        self.alerts_tree = ttk.Treeview(parent, columns=cols, show="headings", height=16)
        for c, h, w in [("id", "ID", 40), ("crypto", "Crypto", 80), ("type", "Type", 110),
                        ("dir", "Direction", 90), ("cible", "Cible", 120),
                        ("status", "Statut", 80), ("count", "Fois", 60)]:
            self.alerts_tree.heading(c, text=h)
            self.alerts_tree.column(c, width=w, anchor="center")

        self.alerts_tree.pack(fill=tk.BOTH, expand=True, padx=8, pady=4)
        self.alerts_tree.tag_configure("on", foreground=C["green"])
        self.alerts_tree.tag_configure("off", foreground=C["muted"])

        bf = tk.Frame(parent, bg=C["bg"])
        bf.pack(fill=tk.X, padx=8, pady=8)
        make_btn(bf, "Supprimer", C["red"], self._del_alert).pack(side=tk.LEFT, padx=4)
        make_btn(bf, "ON/OFF", C["yellow"], self._toggle_alert, fg="black").pack(side=tk.LEFT, padx=4)
        make_btn(bf, "Rafraichir", C["blue"], self._refresh_alerts_tree).pack(side=tk.LEFT, padx=4)

        self.root.after(200, self._refresh_alerts_tree)

    def _refresh_alerts_tree(self):
        for i in self.alerts_tree.get_children():
            self.alerts_tree.delete(i)
        active = sum(1 for a in self.manager.alerts if a["active"])
        self.alerts_count_lbl.config(text=f"{active} actives / {len(self.manager.alerts)} total")
        for a in self.manager.alerts:
            t = "Prix" if a["alert_type"] == "price" else f"Var ({a.get('variation_minutes',60)}min)"
            d = "Hausse" if a["direction"] == "above" else "Baisse"
            v = f"{a['value']} EUR" if a["alert_type"] == "price" else f"{a['value']}%"
            s = "Active" if a["active"] else "OFF"
            tag = "on" if a["active"] else "off"
            self.alerts_tree.insert("", tk.END, values=(a["id"], a["symbol"], t, d, v, s, a["triggered_count"]), tags=(tag,))

    def _del_alert(self):
        sel = self.alerts_tree.selection()
        if not sel:
            return
        for s in sel:
            self.manager.remove_alert(int(self.alerts_tree.item(s, "values")[0]))
        self._refresh_alerts_tree()

    def _toggle_alert(self):
        sel = self.alerts_tree.selection()
        if not sel:
            return
        for s in sel:
            self.manager.toggle_alert(int(self.alerts_tree.item(s, "values")[0]))
        self._refresh_alerts_tree()

    # ══════════════════════════════════════════════════════════════════════
    #  TAB 5: PORTFOLIO (Summary P&L)
    # ══════════════════════════════════════════════════════════════════════

    def build_tab_portfolio(self, parent):
        # Top summary cards
        self.pf_summary_frame = tk.Frame(parent, bg=C["bg"])
        self.pf_summary_frame.pack(fill=tk.X, padx=8, pady=10)

        self.pf_cards = {}
        for key, label in [("invested", "Total Investi"), ("value", "Valeur Actuelle"),
                           ("pnl", "P&L Total"), ("pct", "% Total"), ("fees", "Frais Totaux")]:
            card = tk.Frame(self.pf_summary_frame, bg=C["card"], padx=16, pady=10,
                            highlightbackground=C["border"], highlightthickness=1)
            card.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=4)
            tk.Label(card, text=label, bg=C["card"], fg=C["muted"],
                     font=("Segoe UI", 9)).pack(anchor="w")
            val_lbl = tk.Label(card, text="...", bg=C["card"], fg=C["text"],
                               font=("Segoe UI", 18, "bold"))
            val_lbl.pack(anchor="w")
            self.pf_cards[key] = val_lbl

        # Holdings table
        cols = ("crypto", "qty", "avg", "invested", "current", "value", "pnl", "pct")
        self.pf_tree = ttk.Treeview(parent, columns=cols, show="headings", height=12)
        for c, h, w in [("crypto", "Crypto", 80), ("qty", "Quantite", 100), ("avg", "Prix Moy.", 100),
                        ("invested", "Investi", 100), ("current", "Prix Act.", 100),
                        ("value", "Valeur", 100), ("pnl", "P&L (EUR)", 100), ("pct", "P&L %", 80)]:
            self.pf_tree.heading(c, text=h)
            self.pf_tree.column(c, width=w, anchor="center")

        self.pf_tree.pack(fill=tk.BOTH, expand=True, padx=8, pady=4)
        self.pf_tree.tag_configure("pos", foreground=C["green"])
        self.pf_tree.tag_configure("neg", foreground=C["red"])

        bf = tk.Frame(parent, bg=C["bg"])
        bf.pack(fill=tk.X, padx=8, pady=8)
        make_btn(bf, "Rafraichir Portfolio", C["blue"], self.refresh_portfolio).pack(side=tk.LEFT, padx=4)

        self.root.after(600, self.refresh_portfolio)

    def refresh_portfolio(self):
        def _fetch():
            ids = list(set(t["crypto_id"] for t in self.portfolio.transactions))
            if not ids:
                ids = ["bitcoin"]
            prices = self.fetcher.get_prices(ids)
            summary = self.portfolio.get_portfolio_summary(prices)
            self.root.after(0, lambda: self._update_portfolio(summary, prices))
        threading.Thread(target=_fetch, daemon=True).start()

    def _update_portfolio(self, summary, prices):
        # Cards
        self.pf_cards["invested"].config(text=f"{summary['total_invested']:,.2f} EUR")
        self.pf_cards["value"].config(text=f"{summary['total_current_value']:,.2f} EUR")
        pnl = summary["total_pnl_eur"]
        pct = summary["total_pnl_pct"]
        color = C["green"] if pnl >= 0 else C["red"]
        sign = "+" if pnl >= 0 else ""
        self.pf_cards["pnl"].config(text=f"{sign}{pnl:,.2f} EUR", fg=color)
        self.pf_cards["pct"].config(text=f"{sign}{pct:.2f}%", fg=color)
        self.pf_cards["fees"].config(text=f"{summary['total_fees']:,.2f} EUR")

        # Table
        for i in self.pf_tree.get_children():
            self.pf_tree.delete(i)
        for cid, h in summary["holdings"].items():
            if h["quantity"] == 0:
                continue
            tag = "pos" if h["pnl_eur"] >= 0 else "neg"
            s = "+" if h["pnl_eur"] >= 0 else ""
            self.pf_tree.insert("", tk.END, values=(
                h["symbol"], f"{h['quantity']:.6f}", f"{h['avg_buy_price']:,.4f}",
                f"{h['total_invested']:,.2f}", f"{h['current_price']:,.4f}",
                f"{h['current_value']:,.2f}", f"{s}{h['pnl_eur']:,.2f}",
                f"{s}{h['pnl_pct']:.2f}%",
            ), tags=(tag,))

    # ══════════════════════════════════════════════════════════════════════
    #  TAB 6: TRANSACTIONS (list + add + import CSV)
    # ══════════════════════════════════════════════════════════════════════

    def build_tab_transactions(self, parent):
        # Add form
        form = tk.LabelFrame(parent, text=" Ajouter une transaction ", bg=C["bg"],
                             fg=C["blue"], font=("Segoe UI", 11, "bold"),
                             bd=1, relief="groove", padx=12, pady=10)
        form.pack(fill=tk.X, padx=10, pady=10)

        r = 0
        make_label(form, "Crypto:").grid(row=r, column=0, sticky="w", pady=4)
        self.tx_crypto_var = tk.StringVar()
        names = [f"{v['symbol']} ({k})" for k, v in SUPPORTED_CRYPTOS.items()]
        ttk.Combobox(form, textvariable=self.tx_crypto_var, values=names,
                     width=25, state="readonly").grid(row=r, column=1, sticky="w", pady=4)

        r = 1
        make_label(form, "Type:").grid(row=r, column=0, sticky="w", pady=4)
        self.tx_type_var = tk.StringVar(value="buy")
        txf = tk.Frame(form, bg=C["bg"])
        txf.grid(row=r, column=1, sticky="w", pady=4)
        tk.Radiobutton(txf, text="Achat (Buy)", variable=self.tx_type_var, value="buy",
                       bg=C["bg"], fg=C["green"], selectcolor=C["card"],
                       activebackground=C["bg"], font=("Segoe UI", 10)).pack(side=tk.LEFT, padx=(0, 10))
        tk.Radiobutton(txf, text="Vente (Sell)", variable=self.tx_type_var, value="sell",
                       bg=C["bg"], fg=C["red"], selectcolor=C["card"],
                       activebackground=C["bg"], font=("Segoe UI", 10)).pack(side=tk.LEFT)

        r = 2
        make_label(form, "Quantite:").grid(row=r, column=0, sticky="w", pady=4)
        self.tx_qty_entry = make_entry(form, 15)
        self.tx_qty_entry.grid(row=r, column=1, sticky="w", pady=4)

        r = 3
        make_label(form, "Prix unitaire (EUR):").grid(row=r, column=0, sticky="w", pady=4)
        self.tx_price_entry = make_entry(form, 15)
        self.tx_price_entry.grid(row=r, column=1, sticky="w", pady=4)

        r = 4
        make_label(form, "Frais (EUR):").grid(row=r, column=0, sticky="w", pady=4)
        self.tx_fees_entry = make_entry(form, 10)
        self.tx_fees_entry.insert(0, "0")
        self.tx_fees_entry.grid(row=r, column=1, sticky="w", pady=4)

        r = 5
        make_label(form, "Date (optionnel):").grid(row=r, column=0, sticky="w", pady=4)
        self.tx_date_entry = make_entry(form, 18)
        self.tx_date_entry.insert(0, datetime.now().strftime("%Y-%m-%d %H:%M"))
        self.tx_date_entry.grid(row=r, column=1, sticky="w", pady=4)

        r = 6
        make_label(form, "Notes:").grid(row=r, column=0, sticky="w", pady=4)
        self.tx_notes_entry = make_entry(form, 30)
        self.tx_notes_entry.grid(row=r, column=1, sticky="w", pady=4)

        r = 7
        btn_row = tk.Frame(form, bg=C["bg"])
        btn_row.grid(row=r, column=0, columnspan=2, sticky="w", pady=10)
        make_btn(btn_row, "Ajouter Transaction", C["green"], self._add_tx).pack(side=tk.LEFT, padx=(0, 8))
        make_btn(btn_row, "Importer CSV", C["purple"], self._import_csv).pack(side=tk.LEFT, padx=(0, 8))
        make_btn(btn_row, "Exporter CSV", C["blue"], self._export_csv).pack(side=tk.LEFT)

        # Transaction list
        cols = ("id", "date", "crypto", "type", "qty", "price", "total", "fees", "pnl", "pct", "notes")
        self.tx_tree = ttk.Treeview(parent, columns=cols, show="headings", height=10)
        for c, h, w in [("id", "ID", 60), ("date", "Date", 130), ("crypto", "Crypto", 65),
                        ("type", "Type", 55), ("qty", "Qte", 90), ("price", "Prix", 90),
                        ("total", "Total", 90), ("fees", "Frais", 60),
                        ("pnl", "P&L EUR", 85), ("pct", "P&L %", 70), ("notes", "Notes", 140)]:
            self.tx_tree.heading(c, text=h)
            self.tx_tree.column(c, width=w, anchor="center")

        self.tx_tree.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 4))
        self.tx_tree.tag_configure("pos", foreground=C["green"])
        self.tx_tree.tag_configure("neg", foreground=C["red"])
        self.tx_tree.tag_configure("sell", foreground=C["orange"])

        bf = tk.Frame(parent, bg=C["bg"])
        bf.pack(fill=tk.X, padx=8, pady=(0, 8))
        make_btn(bf, "Supprimer Selection", C["red"], self._del_tx).pack(side=tk.LEFT, padx=4)
        make_btn(bf, "Rafraichir", C["blue"], self._refresh_tx_tree).pack(side=tk.LEFT, padx=4)

        self.root.after(300, self._refresh_tx_tree)

    def _add_tx(self):
        combo = self.tx_crypto_var.get()
        cid = None
        for k, v in SUPPORTED_CRYPTOS.items():
            if f"{v['symbol']} ({k})" == combo:
                cid = k
                break
        if not cid:
            messagebox.showerror("Erreur", "Selectionne une crypto.")
            return
        try:
            qty = float(self.tx_qty_entry.get().replace(",", "."))
            price = float(self.tx_price_entry.get().replace(",", "."))
            fees = float(self.tx_fees_entry.get().replace(",", ".") or "0")
        except ValueError:
            messagebox.showerror("Erreur", "Valeurs numeriques invalides.")
            return
        self.portfolio.add_transaction(
            crypto_id=cid, tx_type=self.tx_type_var.get(), quantity=qty,
            price_eur=price, date_str=self.tx_date_entry.get(),
            fees=fees, notes=self.tx_notes_entry.get())
        self.tx_qty_entry.delete(0, tk.END)
        self.tx_price_entry.delete(0, tk.END)
        self.tx_notes_entry.delete(0, tk.END)
        self._refresh_tx_tree()
        self.refresh_portfolio()
        messagebox.showinfo("OK", "Transaction ajoutee !")

    def _import_csv(self):
        path = filedialog.askopenfilename(filetypes=[("CSV", "*.csv"), ("All", "*.*")])
        if path:
            count = self.portfolio.import_csv(path)
            messagebox.showinfo("Import", f"{count} transactions importees.")
            self._refresh_tx_tree()
            self.refresh_portfolio()

    def _export_csv(self):
        path = filedialog.asksaveasfilename(defaultextension=".csv",
                                            filetypes=[("CSV", "*.csv")])
        if path:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.DictWriter(f, fieldnames=[
                    "crypto_id", "type", "quantity", "price_eur", "date", "fees", "notes"])
                writer.writeheader()
                for tx in self.portfolio.transactions:
                    writer.writerow({
                        "crypto_id": tx["crypto_id"], "type": tx["type"],
                        "quantity": tx["quantity"], "price_eur": tx["price_eur"],
                        "date": tx["date"], "fees": tx.get("fees", 0),
                        "notes": tx.get("notes", ""),
                    })
            messagebox.showinfo("Export", f"Exporte vers {path}")

    def _refresh_tx_tree(self):
        for i in self.tx_tree.get_children():
            self.tx_tree.delete(i)
        prices = self.fetcher.last_prices
        for tx in reversed(self.portfolio.transactions):
            pnl_data = self.portfolio.get_transaction_pnl(tx, prices)
            tag = "pos" if pnl_data["pnl_eur"] >= 0 else "neg"
            if tx["type"] == "sell":
                tag = "sell"
            s = "+" if pnl_data["pnl_eur"] >= 0 else ""
            self.tx_tree.insert("", tk.END, values=(
                tx["id"], tx["date"], tx["symbol"],
                "ACHAT" if tx["type"] == "buy" else "VENTE",
                f"{tx['quantity']:.6f}", f"{tx['price_eur']:,.4f}",
                f"{tx['total_eur']:,.2f}", f"{tx.get('fees', 0):.2f}",
                f"{s}{pnl_data['pnl_eur']:,.2f}", f"{s}{pnl_data['pnl_pct']:.1f}%",
                tx.get("notes", ""),
            ), tags=(tag,))

    def _del_tx(self):
        sel = self.tx_tree.selection()
        if not sel:
            return
        for s in sel:
            self.portfolio.remove_transaction(self.tx_tree.item(s, "values")[0])
        self._refresh_tx_tree()
        self.refresh_portfolio()

    # ══════════════════════════════════════════════════════════════════════
    #  TAB 7: ACTIONS (signaux, notes, watchlist)
    # ══════════════════════════════════════════════════════════════════════

    def build_tab_actions(self, parent):
        form = tk.LabelFrame(parent, text=" Nouvelle Action / Signal ", bg=C["bg"],
                             fg=C["purple"], font=("Segoe UI", 11, "bold"),
                             bd=1, relief="groove", padx=12, pady=10)
        form.pack(fill=tk.X, padx=10, pady=10)

        make_label(form, "Crypto:").grid(row=0, column=0, sticky="w", pady=4)
        self.act_crypto_var = tk.StringVar()
        names = [f"{v['symbol']} ({k})" for k, v in SUPPORTED_CRYPTOS.items()]
        ttk.Combobox(form, textvariable=self.act_crypto_var, values=names,
                     width=25, state="readonly").grid(row=0, column=1, sticky="w", pady=4)

        make_label(form, "Type:").grid(row=1, column=0, sticky="w", pady=4)
        self.act_type_var = tk.StringVar(value="note")
        atf = tk.Frame(form, bg=C["bg"])
        atf.grid(row=1, column=1, columnspan=2, sticky="w", pady=4)
        for txt, val, clr in [("Note", "note", C["text"]), ("Buy Signal", "buy_signal", C["green"]),
                               ("Sell Signal", "sell_signal", C["red"]), ("Watch", "watch", C["yellow"])]:
            tk.Radiobutton(atf, text=txt, variable=self.act_type_var, value=val,
                           bg=C["bg"], fg=clr, selectcolor=C["card"],
                           activebackground=C["bg"], font=("Segoe UI", 10)).pack(side=tk.LEFT, padx=(0, 8))

        make_label(form, "Prix cible:").grid(row=2, column=0, sticky="w", pady=4)
        self.act_price_entry = make_entry(form, 15)
        self.act_price_entry.grid(row=2, column=1, sticky="w", pady=4)
        make_label(form, "(optionnel)", "small").grid(row=2, column=2, sticky="w", padx=6)

        make_label(form, "Note:").grid(row=3, column=0, sticky="w", pady=4)
        self.act_note_entry = make_entry(form, 40)
        self.act_note_entry.grid(row=3, column=1, columnspan=2, sticky="w", pady=4)

        make_btn(form, "Ajouter Action", C["purple"], self._add_action).grid(
            row=4, column=0, columnspan=3, sticky="w", pady=10)

        # Actions list
        cols = ("id", "date", "crypto", "type", "target", "note", "status")
        self.act_tree = ttk.Treeview(parent, columns=cols, show="headings", height=12)
        for c, h, w in [("id", "ID", 60), ("date", "Date", 140), ("crypto", "Crypto", 70),
                        ("type", "Type", 100), ("target", "Prix Cible", 100),
                        ("note", "Note", 250), ("status", "Statut", 80)]:
            self.act_tree.heading(c, text=h)
            self.act_tree.column(c, width=w, anchor="center")
        self.act_tree.column("note", anchor="w")

        self.act_tree.pack(fill=tk.BOTH, expand=True, padx=8, pady=4)
        self.act_tree.tag_configure("buy_signal", foreground=C["green"])
        self.act_tree.tag_configure("sell_signal", foreground=C["red"])
        self.act_tree.tag_configure("watch", foreground=C["yellow"])
        self.act_tree.tag_configure("note", foreground=C["text"])
        self.act_tree.tag_configure("resolved", foreground=C["muted"])

        bf = tk.Frame(parent, bg=C["bg"])
        bf.pack(fill=tk.X, padx=8, pady=8)
        make_btn(bf, "Marquer Resolu", C["green"], self._resolve_action).pack(side=tk.LEFT, padx=4)
        make_btn(bf, "Supprimer", C["red"], self._del_action).pack(side=tk.LEFT, padx=4)
        make_btn(bf, "Rafraichir", C["blue"], self._refresh_actions).pack(side=tk.LEFT, padx=4)

        self.root.after(400, self._refresh_actions)

    def _add_action(self):
        combo = self.act_crypto_var.get()
        cid = None
        for k, v in SUPPORTED_CRYPTOS.items():
            if f"{v['symbol']} ({k})" == combo:
                cid = k
                break
        if not cid:
            messagebox.showerror("Erreur", "Selectionne une crypto.")
            return
        target = 0
        try:
            t = self.act_price_entry.get().replace(",", ".")
            if t:
                target = float(t)
        except ValueError:
            pass
        self.actions.add_action(cid, self.act_type_var.get(), self.act_note_entry.get(), target)
        self.act_note_entry.delete(0, tk.END)
        self.act_price_entry.delete(0, tk.END)
        self._refresh_actions()

    def _resolve_action(self):
        sel = self.act_tree.selection()
        for s in sel:
            self.actions.resolve(self.act_tree.item(s, "values")[0])
        self._refresh_actions()

    def _del_action(self):
        sel = self.act_tree.selection()
        for s in sel:
            self.actions.remove(self.act_tree.item(s, "values")[0])
        self._refresh_actions()

    def _refresh_actions(self):
        for i in self.act_tree.get_children():
            self.act_tree.delete(i)
        type_labels = {"buy_signal": "BUY SIGNAL", "sell_signal": "SELL SIGNAL",
                       "watch": "WATCH", "note": "NOTE"}
        for a in reversed(self.actions.actions):
            date_str = a.get("created_at", "?")
            try:
                date_str = datetime.fromisoformat(date_str).strftime("%d/%m/%Y %H:%M")
            except Exception:
                pass
            tp = a.get("target_price", 0)
            tp_str = f"{tp:,.2f} EUR" if tp > 0 else "-"
            status = "Resolu" if a["resolved"] else "Actif"
            tag = "resolved" if a["resolved"] else a["action_type"]
            self.act_tree.insert("", tk.END, values=(
                a["id"], date_str, a["symbol"], type_labels.get(a["action_type"], a["action_type"]),
                tp_str, a.get("note", ""), status,
            ), tags=(tag,))

    # ══════════════════════════════════════════════════════════════════════
    #  TAB 8: HISTORIQUE
    # ══════════════════════════════════════════════════════════════════════

    def build_tab_history(self, parent):
        hdr = tk.Frame(parent, bg=C["bg"])
        hdr.pack(fill=tk.X, padx=8, pady=(10, 4))
        make_label(hdr, "Historique des Alertes Declenchees", "header").pack(side=tk.LEFT)
        make_btn(hdr, "Rafraichir", C["blue"], self._refresh_history).pack(side=tk.RIGHT)

        cols = ("time", "crypto", "type", "dir", "target", "actual", "source")
        self.hist_tree = ttk.Treeview(parent, columns=cols, show="headings", height=18)
        for c, h, w in [("time", "Date/Heure", 160), ("crypto", "Crypto", 70), ("type", "Type", 80),
                        ("dir", "Direction", 80), ("target", "Cible", 110),
                        ("actual", "Prix Reel", 120), ("source", "Source", 90)]:
            self.hist_tree.heading(c, text=h)
            self.hist_tree.column(c, width=w, anchor="center")

        self.hist_tree.pack(fill=tk.BOTH, expand=True, padx=8, pady=4)
        self.root.after(500, self._refresh_history)

    def _refresh_history(self):
        for i in self.hist_tree.get_children():
            self.hist_tree.delete(i)
        for r in reversed(self.manager.history[-200:]):
            ts = r.get("triggered_at", "?")
            try:
                ts = datetime.fromisoformat(ts).strftime("%d/%m/%Y %H:%M:%S")
            except Exception:
                pass
            tgt = str(r.get("target", "?"))
            tgt += "%" if r.get("type") == "variation" else " EUR"
            d = "Hausse" if r.get("direction") == "above" else "Baisse"
            self.hist_tree.insert("", tk.END, values=(
                ts, r.get("crypto", "?"), r.get("type", "?"), d,
                tgt, f"{r.get('actual_price', 0):,.2f} EUR", r.get("source", "?"),
            ))

    # ══════════════════════════════════════════════════════════════════════
    #  MONITORING ENGINE
    # ══════════════════════════════════════════════════════════════════════

    def toggle_monitoring(self):
        if self.monitoring:
            self.monitoring = False
            self.btn_monitor.config(text="Demarrer Monitoring", bg=C["green"])
            self.status_lbl.config(text="  ARRETE  ", bg=C["red"])
        else:
            self.monitoring = True
            self.btn_monitor.config(text="Arreter Monitoring", bg=C["red"])
            self.status_lbl.config(text="  EN COURS  ", bg=C["green"])
            threading.Thread(target=self._monitor_loop, daemon=True).start()

    def _monitor_loop(self):
        while self.monitoring:
            try:
                active_ids = list(set(a["crypto_id"] for a in self.manager.alerts if a["active"]))
                if active_ids:
                    prices = self.fetcher.get_prices(active_ids)
                    triggered = self.manager.check_alerts(prices)
                    for alert, record in triggered:
                        sym = alert["symbol"]
                        price = record["actual_price"]
                        if alert["alert_type"] == "price":
                            d = "au-dessus" if alert["direction"] == "above" else "en-dessous"
                            title = f"{sym} : {price:,.2f} EUR !"
                            msg = f"{sym} est {d} de {alert['value']} EUR\nPrix: {price:,.2f} EUR"
                        else:
                            d = "hausse" if alert["direction"] == "above" else "baisse"
                            title = f"{sym} — Variation !"
                            msg = f"{sym} en {d} de {alert['value']}%+\nPrix: {price:,.2f} EUR"
                        self.notifier.send(title, msg, alert.get("sound_file", ""))
                    self.root.after(0, self._refresh_alerts_tree)
                    self.root.after(0, self._refresh_history)
            except Exception as e:
                print(f"[Monitor] {e}")
            time.sleep(CHECK_INTERVAL)


# ═══════════════════════════════════════════════════════════════════════════
#  MAIN
# ═══════════════════════════════════════════════════════════════════════════

def main():
    root = tk.Tk()
    try:
        from ctypes import windll, byref, c_int, sizeof
        root.update()
        hwnd = windll.user32.GetParent(root.winfo_id())
        windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, byref(c_int(1)), sizeof(c_int))
    except Exception:
        pass
    CryptoAlertApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
