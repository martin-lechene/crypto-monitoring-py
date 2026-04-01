#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════╗
║          CRYPTO PRICE ALERT - GUI Edition            ║
║  Notifications Windows + Multi-targets + Historique  ║
╚══════════════════════════════════════════════════════╝

Features:
  - Interface graphique (tkinter)
  - Alertes de prix (au-dessus / en-dessous d'un seuil)
  - Alertes de variation en % (hausse/baisse sur X minutes)
  - Multi-targets par crypto (ex: BTC à 70k, 75k, 80k)
  - Notifications Windows (toast)
  - Son personnalisé par alerte
  - Historique complet des alertes déclenchées
  - Double source: CoinGecko + Coinbase (fallback)
  - Sauvegarde/chargement automatique (JSON)

Usage:
  pip install requests plyer
  python src/crypto_alerts.py
"""

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import threading
import json
import time
import os
import sys
import winsound
from datetime import datetime, timedelta
from pathlib import Path

try:
    import requests
except ImportError:
    print("Installation de requests...")
    os.system(f"{sys.executable} -m pip install requests")
    import requests

try:
    from plyer import notification
except ImportError:
    print("Installation de plyer...")
    os.system(f"{sys.executable} -m pip install plyer")
    from plyer import notification


# ─── CONFIG ──────────────────────────────────────────────────────────────────

APP_TITLE = "Crypto Price Alerts"
ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
DATA_FILE = DATA_DIR / "crypto_alerts_data.json"
HISTORY_FILE = DATA_DIR / "crypto_alerts_history.json"
CHECK_INTERVAL = 30  # seconds between price checks
COINGECKO_API = "https://api.coingecko.com/api/v3"
COINBASE_API = "https://api.coinbase.com/v2"

# Top cryptos disponibles (id CoinGecko -> symbole Coinbase)
SUPPORTED_CRYPTOS = {
    "bitcoin": {"symbol": "BTC", "coinbase": "BTC-EUR"},
    "ethereum": {"symbol": "ETH", "coinbase": "ETH-EUR"},
    "solana": {"symbol": "SOL", "coinbase": "SOL-EUR"},
    "ripple": {"symbol": "XRP", "coinbase": "XRP-EUR"},
    "binancecoin": {"symbol": "BNB", "coinbase": "BNB-EUR"},
    "dogecoin": {"symbol": "DOGE", "coinbase": "DOGE-EUR"},
    "cardano": {"symbol": "ADA", "coinbase": "ADA-EUR"},
    "polkadot": {"symbol": "DOT", "coinbase": "DOT-EUR"},
    "chainlink": {"symbol": "LINK", "coinbase": "LINK-EUR"},
    "avalanche-2": {"symbol": "AVAX", "coinbase": "AVAX-EUR"},
    "tron": {"symbol": "TRX", "coinbase": "TRX-EUR"},
    "polygon": {"symbol": "MATIC", "coinbase": "MATIC-EUR"},
    "litecoin": {"symbol": "LTC", "coinbase": "LTC-EUR"},
    "uniswap": {"symbol": "UNI", "coinbase": "UNI-EUR"},
    "stellar": {"symbol": "XLM", "coinbase": "XLM-EUR"},
    "near": {"symbol": "NEAR", "coinbase": "NEAR-EUR"},
    "aptos": {"symbol": "APT", "coinbase": "APT-EUR"},
    "sui": {"symbol": "SUI", "coinbase": "SUI-EUR"},
    "pepe": {"symbol": "PEPE", "coinbase": "PEPE-EUR"},
    "shiba-inu": {"symbol": "SHIB", "coinbase": "SHIB-EUR"},
}

# Couleurs theme sombre
COLORS = {
    "bg": "#0d1117",
    "card": "#161b22",
    "border": "#30363d",
    "text": "#e6edf3",
    "muted": "#8b949e",
    "green": "#3fb950",
    "red": "#f85149",
    "yellow": "#d29922",
    "blue": "#58a6ff",
    "purple": "#bc8cff",
    "entry_bg": "#21262d",
}


# ─── PRICE FETCHER ───────────────────────────────────────────────────────────

class PriceFetcher:
    """Fetches prices from CoinGecko (primary) and Coinbase (fallback)."""

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({"Accept": "application/json"})
        self.last_prices = {}
        self.price_history = {}  # {crypto_id: [(timestamp, price), ...]}

    def fetch_coingecko(self, crypto_ids: list) -> dict:
        """Fetch prices from CoinGecko API."""
        try:
            ids_str = ",".join(crypto_ids)
            url = f"{COINGECKO_API}/simple/price?ids={ids_str}&vs_currencies=eur&include_24hr_change=true"
            resp = self.session.get(url, timeout=10)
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
            print(f"[CoinGecko Error] {e}")
            return {}

    def fetch_coinbase(self, crypto_id: str) -> dict:
        """Fetch price from Coinbase API as fallback."""
        try:
            info = SUPPORTED_CRYPTOS.get(crypto_id)
            if not info:
                return {}
            pair = info["coinbase"]
            url = f"{COINBASE_API}/prices/{pair}/spot"
            resp = self.session.get(url, timeout=10)
            resp.raise_for_status()
            data = resp.json()
            price = float(data["data"]["amount"])
            return {
                crypto_id: {
                    "price": price,
                    "change_24h": 0,
                    "source": "Coinbase",
                }
            }
        except Exception as e:
            print(f"[Coinbase Error] {e}")
            return {}

    def get_prices(self, crypto_ids: list) -> dict:
        """Get prices using CoinGecko first, Coinbase as fallback."""
        prices = self.fetch_coingecko(crypto_ids)

        # Fallback to Coinbase for missing cryptos
        for cid in crypto_ids:
            if cid not in prices:
                cb_price = self.fetch_coinbase(cid)
                prices.update(cb_price)

        # Update history
        now = time.time()
        for cid, data in prices.items():
            if cid not in self.price_history:
                self.price_history[cid] = []
            self.price_history[cid].append((now, data["price"]))
            # Keep only last 2 hours of history
            cutoff = now - 7200
            self.price_history[cid] = [
                (t, p) for t, p in self.price_history[cid] if t > cutoff
            ]

        self.last_prices = prices
        return prices

    def get_variation(self, crypto_id: str, minutes: int) -> float | None:
        """Calculate % variation over the last N minutes."""
        history = self.price_history.get(crypto_id, [])
        if len(history) < 2:
            return None
        now = time.time()
        target_time = now - (minutes * 60)
        # Find the closest price to target_time
        closest = min(history, key=lambda x: abs(x[0] - target_time))
        if abs(closest[0] - target_time) > minutes * 60:
            return None  # No data close enough
        current = history[-1][1]
        old = closest[1]
        if old == 0:
            return None
        return ((current - old) / old) * 100


# ─── ALERT MANAGER ───────────────────────────────────────────────────────────

class AlertManager:
    """Manages alerts: creation, checking, triggering, persistence."""

    def __init__(self):
        self.alerts = []  # List of alert dicts
        self.history = []  # List of triggered alert records
        self.next_id = 1
        self.load()

    def add_alert(self, crypto_id: str, alert_type: str, direction: str,
                  value: float, sound_file: str = "", repeat: bool = False,
                  variation_minutes: int = 60) -> dict:
        """
        Add a new alert.
        alert_type: 'price' or 'variation'
        direction: 'above' or 'below'
        value: target price (EUR) or target % variation
        """
        alert = {
            "id": self.next_id,
            "crypto_id": crypto_id,
            "symbol": SUPPORTED_CRYPTOS.get(crypto_id, {}).get("symbol", "???"),
            "alert_type": alert_type,
            "direction": direction,
            "value": value,
            "sound_file": sound_file,
            "repeat": repeat,
            "variation_minutes": variation_minutes,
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

    def check_alerts(self, prices: dict, fetcher: PriceFetcher) -> list:
        """Check all active alerts against current prices. Returns triggered alerts."""
        triggered = []
        for alert in self.alerts:
            if not alert["active"]:
                continue
            cid = alert["crypto_id"]
            if cid not in prices:
                continue

            current_price = prices[cid]["price"]
            should_trigger = False

            if alert["alert_type"] == "price":
                if alert["direction"] == "above" and current_price >= alert["value"]:
                    should_trigger = True
                elif alert["direction"] == "below" and current_price <= alert["value"]:
                    should_trigger = True

            elif alert["alert_type"] == "variation":
                variation = fetcher.get_variation(cid, alert["variation_minutes"])
                if variation is not None:
                    if alert["direction"] == "above" and variation >= alert["value"]:
                        should_trigger = True
                    elif alert["direction"] == "below" and variation <= -alert["value"]:
                        should_trigger = True

            if should_trigger:
                alert["triggered_count"] += 1
                record = {
                    "alert_id": alert["id"],
                    "crypto": alert["symbol"],
                    "type": alert["alert_type"],
                    "direction": alert["direction"],
                    "target": alert["value"],
                    "actual_price": current_price,
                    "source": prices[cid].get("source", "?"),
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
        data = {"next_id": self.next_id, "alerts": self.alerts}
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    def load(self):
        if DATA_FILE.exists():
            try:
                with open(DATA_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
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
                with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                    self.history = json.load(f)
            except Exception:
                pass


# ─── NOTIFICATION ENGINE ─────────────────────────────────────────────────────

class NotificationEngine:
    """Handles Windows toast notifications and sounds."""

    @staticmethod
    def notify(title: str, message: str, sound_file: str = ""):
        """Send a Windows toast notification + optional sound."""
        try:
            notification.notify(
                title=title,
                message=message,
                app_name=APP_TITLE,
                timeout=10,
            )
        except Exception as e:
            print(f"[Notification Error] {e}")

        # Play sound
        try:
            if sound_file and os.path.exists(sound_file):
                winsound.PlaySound(sound_file, winsound.SND_FILENAME | winsound.SND_ASYNC)
            else:
                # Default system beep
                winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
        except Exception:
            pass


# ─── GUI APPLICATION ─────────────────────────────────────────────────────────

class CryptoAlertApp:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("1050x750")
        self.root.configure(bg=COLORS["bg"])
        self.root.minsize(900, 600)

        # Engine
        self.fetcher = PriceFetcher()
        self.manager = AlertManager()
        self.manager.load_history()
        self.notifier = NotificationEngine()
        self.monitoring = False
        self.monitor_thread = None

        # Style
        self.setup_styles()

        # Layout
        self.build_ui()

        # Initial price fetch
        self.root.after(500, self.refresh_prices)

    def setup_styles(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Dark.TFrame", background=COLORS["bg"])
        style.configure("Card.TFrame", background=COLORS["card"])
        style.configure("Dark.TLabel", background=COLORS["bg"], foreground=COLORS["text"], font=("Segoe UI", 10))
        style.configure("Card.TLabel", background=COLORS["card"], foreground=COLORS["text"], font=("Segoe UI", 10))
        style.configure("Title.TLabel", background=COLORS["bg"], foreground=COLORS["blue"], font=("Segoe UI", 18, "bold"))
        style.configure("Header.TLabel", background=COLORS["bg"], foreground=COLORS["text"], font=("Segoe UI", 13, "bold"))
        style.configure("Muted.TLabel", background=COLORS["bg"], foreground=COLORS["muted"], font=("Segoe UI", 9))
        style.configure("MutedCard.TLabel", background=COLORS["card"], foreground=COLORS["muted"], font=("Segoe UI", 9))
        style.configure("Green.TLabel", background=COLORS["bg"], foreground=COLORS["green"], font=("Segoe UI", 10, "bold"))
        style.configure("Red.TLabel", background=COLORS["bg"], foreground=COLORS["red"], font=("Segoe UI", 10, "bold"))
        style.configure("Status.TLabel", background=COLORS["card"], foreground=COLORS["yellow"], font=("Segoe UI", 10, "bold"))
        style.configure("Green.TButton", background=COLORS["green"], foreground="white", font=("Segoe UI", 10, "bold"))
        style.configure("Red.TButton", background=COLORS["red"], foreground="white", font=("Segoe UI", 10, "bold"))
        style.configure("Blue.TButton", background=COLORS["blue"], foreground="white", font=("Segoe UI", 10, "bold"))

    def build_ui(self):
        # ── Main container
        main = ttk.Frame(self.root, style="Dark.TFrame")
        main.pack(fill=tk.BOTH, expand=True, padx=16, pady=12)

        # ── Title bar
        title_frame = ttk.Frame(main, style="Dark.TFrame")
        title_frame.pack(fill=tk.X, pady=(0, 12))
        ttk.Label(title_frame, text="Crypto Price Alerts", style="Title.TLabel").pack(side=tk.LEFT)

        # Status + controls
        ctrl_frame = ttk.Frame(title_frame, style="Dark.TFrame")
        ctrl_frame.pack(side=tk.RIGHT)
        self.status_label = ttk.Label(ctrl_frame, text="ARRETE", style="Red.TLabel")
        self.status_label.pack(side=tk.LEFT, padx=(0, 12))
        self.btn_toggle = tk.Button(
            ctrl_frame, text="Demarrer le monitoring", bg=COLORS["green"],
            fg="white", font=("Segoe UI", 10, "bold"), relief="flat", padx=14, pady=4,
            cursor="hand2", command=self.toggle_monitoring,
        )
        self.btn_toggle.pack(side=tk.LEFT)

        # ── Notebook (tabs)
        self.notebook = ttk.Notebook(main)
        self.notebook.pack(fill=tk.BOTH, expand=True)

        # Tab 1: Prix live
        self.tab_prices = ttk.Frame(self.notebook, style="Dark.TFrame")
        self.notebook.add(self.tab_prices, text="  Prix Live  ")
        self.build_prices_tab()

        # Tab 2: Creer alerte
        self.tab_create = ttk.Frame(self.notebook, style="Dark.TFrame")
        self.notebook.add(self.tab_create, text="  Creer Alerte  ")
        self.build_create_tab()

        # Tab 3: Mes alertes
        self.tab_alerts = ttk.Frame(self.notebook, style="Dark.TFrame")
        self.notebook.add(self.tab_alerts, text="  Mes Alertes  ")
        self.build_alerts_tab()

        # Tab 4: Historique
        self.tab_history = ttk.Frame(self.notebook, style="Dark.TFrame")
        self.notebook.add(self.tab_history, text="  Historique  ")
        self.build_history_tab()

    # ── TAB: PRIX LIVE ───────────────────────────────────────────────────

    def build_prices_tab(self):
        frame = ttk.Frame(self.tab_prices, style="Dark.TFrame")
        frame.pack(fill=tk.BOTH, expand=True, pady=8)

        # Header
        hdr = ttk.Frame(frame, style="Dark.TFrame")
        hdr.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(hdr, text="Prix en temps reel (EUR)", style="Header.TLabel").pack(side=tk.LEFT)
        btn_refresh = tk.Button(
            hdr, text="Actualiser", bg=COLORS["blue"], fg="white",
            font=("Segoe UI", 9, "bold"), relief="flat", padx=10, pady=2,
            cursor="hand2", command=self.refresh_prices,
        )
        btn_refresh.pack(side=tk.RIGHT)
        self.price_source_label = ttk.Label(hdr, text="", style="Muted.TLabel")
        self.price_source_label.pack(side=tk.RIGHT, padx=12)

        # Treeview
        columns = ("symbol", "price", "change24h", "source")
        self.price_tree = ttk.Treeview(frame, columns=columns, show="headings", height=18)
        self.price_tree.heading("symbol", text="Crypto")
        self.price_tree.heading("price", text="Prix (EUR)")
        self.price_tree.heading("change24h", text="Variation 24h")
        self.price_tree.heading("source", text="Source")
        self.price_tree.column("symbol", width=140)
        self.price_tree.column("price", width=180)
        self.price_tree.column("change24h", width=160)
        self.price_tree.column("source", width=120)

        scrollbar = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=self.price_tree.yview)
        self.price_tree.configure(yscrollcommand=scrollbar.set)
        self.price_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    def refresh_prices(self):
        """Fetch and display current prices."""
        def fetch():
            crypto_ids = list(SUPPORTED_CRYPTOS.keys())
            prices = self.fetcher.get_prices(crypto_ids)
            self.root.after(0, lambda: self.update_price_tree(prices))

        threading.Thread(target=fetch, daemon=True).start()

    def update_price_tree(self, prices: dict):
        for item in self.price_tree.get_children():
            self.price_tree.delete(item)

        for cid, info in SUPPORTED_CRYPTOS.items():
            if cid in prices:
                p = prices[cid]
                price_str = f"{p['price']:,.4f} EUR" if p['price'] < 1 else f"{p['price']:,.2f} EUR"
                change = p.get("change_24h", 0) or 0
                change_str = f"{change:+.2f}%"
                tag = "positive" if change >= 0 else "negative"
                self.price_tree.insert("", tk.END, values=(
                    f"{info['symbol']}  ({cid})",
                    price_str,
                    change_str,
                    p.get("source", "?"),
                ), tags=(tag,))

        self.price_tree.tag_configure("positive", foreground=COLORS["green"])
        self.price_tree.tag_configure("negative", foreground=COLORS["red"])
        self.price_source_label.config(text=f"Mis a jour: {datetime.now().strftime('%H:%M:%S')}")

    # ── TAB: CREER ALERTE ────────────────────────────────────────────────

    def build_create_tab(self):
        frame = ttk.Frame(self.tab_create, style="Dark.TFrame")
        frame.pack(fill=tk.BOTH, expand=True, pady=12, padx=20)

        ttk.Label(frame, text="Nouvelle Alerte", style="Header.TLabel").grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 16))

        # Row 1: Crypto selection
        ttk.Label(frame, text="Crypto:", style="Dark.TLabel").grid(row=1, column=0, sticky="w", pady=6)
        self.crypto_var = tk.StringVar()
        crypto_names = [f"{v['symbol']} ({k})" for k, v in SUPPORTED_CRYPTOS.items()]
        self.crypto_combo = ttk.Combobox(frame, textvariable=self.crypto_var,
                                         values=crypto_names, width=35, state="readonly")
        self.crypto_combo.grid(row=1, column=1, columnspan=2, sticky="w", pady=6)
        self.crypto_combo.current(0)

        # Row 2: Alert type
        ttk.Label(frame, text="Type d'alerte:", style="Dark.TLabel").grid(row=2, column=0, sticky="w", pady=6)
        self.type_var = tk.StringVar(value="price")
        type_frame = ttk.Frame(frame, style="Dark.TFrame")
        type_frame.grid(row=2, column=1, columnspan=2, sticky="w", pady=6)
        tk.Radiobutton(type_frame, text="Prix cible (EUR)", variable=self.type_var,
                       value="price", bg=COLORS["bg"], fg=COLORS["text"],
                       selectcolor=COLORS["card"], activebackground=COLORS["bg"],
                       activeforeground=COLORS["text"], font=("Segoe UI", 10),
                       command=self.on_type_change).pack(side=tk.LEFT, padx=(0, 16))
        tk.Radiobutton(type_frame, text="Variation %", variable=self.type_var,
                       value="variation", bg=COLORS["bg"], fg=COLORS["text"],
                       selectcolor=COLORS["card"], activebackground=COLORS["bg"],
                       activeforeground=COLORS["text"], font=("Segoe UI", 10),
                       command=self.on_type_change).pack(side=tk.LEFT)

        # Row 3: Direction
        ttk.Label(frame, text="Direction:", style="Dark.TLabel").grid(row=3, column=0, sticky="w", pady=6)
        self.dir_var = tk.StringVar(value="above")
        dir_frame = ttk.Frame(frame, style="Dark.TFrame")
        dir_frame.grid(row=3, column=1, columnspan=2, sticky="w", pady=6)
        tk.Radiobutton(dir_frame, text="Au-dessus / Hausse", variable=self.dir_var,
                       value="above", bg=COLORS["bg"], fg=COLORS["green"],
                       selectcolor=COLORS["card"], activebackground=COLORS["bg"],
                       activeforeground=COLORS["green"], font=("Segoe UI", 10)).pack(side=tk.LEFT, padx=(0, 16))
        tk.Radiobutton(dir_frame, text="En-dessous / Baisse", variable=self.dir_var,
                       value="below", bg=COLORS["bg"], fg=COLORS["red"],
                       selectcolor=COLORS["card"], activebackground=COLORS["bg"],
                       activeforeground=COLORS["red"], font=("Segoe UI", 10)).pack(side=tk.LEFT)

        # Row 4: Target value
        ttk.Label(frame, text="Valeur cible:", style="Dark.TLabel").grid(row=4, column=0, sticky="w", pady=6)
        self.value_entry = tk.Entry(frame, width=20, bg=COLORS["entry_bg"],
                                    fg=COLORS["text"], insertbackground=COLORS["text"],
                                    font=("Segoe UI", 11), relief="flat")
        self.value_entry.grid(row=4, column=1, sticky="w", pady=6)
        self.value_unit_label = ttk.Label(frame, text="EUR", style="Muted.TLabel")
        self.value_unit_label.grid(row=4, column=2, sticky="w", padx=8, pady=6)

        # Row 5: Variation minutes (only for variation type)
        self.var_minutes_label = ttk.Label(frame, text="Sur combien de min:", style="Dark.TLabel")
        self.var_minutes_entry = tk.Entry(frame, width=10, bg=COLORS["entry_bg"],
                                          fg=COLORS["text"], insertbackground=COLORS["text"],
                                          font=("Segoe UI", 11), relief="flat")
        self.var_minutes_entry.insert(0, "60")
        # Hidden by default
        self.var_minutes_label.grid(row=5, column=0, sticky="w", pady=6)
        self.var_minutes_entry.grid(row=5, column=1, sticky="w", pady=6)
        self.var_minutes_label.grid_remove()
        self.var_minutes_entry.grid_remove()

        # Row 6: Sound file
        ttk.Label(frame, text="Son (optionnel):", style="Dark.TLabel").grid(row=6, column=0, sticky="w", pady=6)
        sound_frame = ttk.Frame(frame, style="Dark.TFrame")
        sound_frame.grid(row=6, column=1, columnspan=2, sticky="w", pady=6)
        self.sound_entry = tk.Entry(sound_frame, width=28, bg=COLORS["entry_bg"],
                                    fg=COLORS["text"], insertbackground=COLORS["text"],
                                    font=("Segoe UI", 10), relief="flat")
        self.sound_entry.pack(side=tk.LEFT)
        tk.Button(sound_frame, text="Parcourir", bg=COLORS["border"],
                  fg=COLORS["text"], font=("Segoe UI", 9), relief="flat",
                  padx=8, cursor="hand2", command=self.browse_sound).pack(side=tk.LEFT, padx=6)

        # Row 7: Repeat
        self.repeat_var = tk.BooleanVar(value=False)
        tk.Checkbutton(frame, text="Repeter l'alerte (ne pas desactiver apres declenchement)",
                       variable=self.repeat_var, bg=COLORS["bg"], fg=COLORS["text"],
                       selectcolor=COLORS["card"], activebackground=COLORS["bg"],
                       activeforeground=COLORS["text"], font=("Segoe UI", 10)).grid(
            row=7, column=0, columnspan=3, sticky="w", pady=12)

        # Row 8: Submit button
        tk.Button(frame, text="Creer l'alerte", bg=COLORS["green"], fg="white",
                  font=("Segoe UI", 12, "bold"), relief="flat", padx=24, pady=8,
                  cursor="hand2", command=self.create_alert).grid(
            row=8, column=0, columnspan=3, sticky="w", pady=16)

        # Configure grid weights
        frame.columnconfigure(1, weight=1)

    def on_type_change(self):
        if self.type_var.get() == "variation":
            self.value_unit_label.config(text="%")
            self.var_minutes_label.grid()
            self.var_minutes_entry.grid()
        else:
            self.value_unit_label.config(text="EUR")
            self.var_minutes_label.grid_remove()
            self.var_minutes_entry.grid_remove()

    def browse_sound(self):
        path = filedialog.askopenfilename(filetypes=[("WAV files", "*.wav"), ("All", "*.*")])
        if path:
            self.sound_entry.delete(0, tk.END)
            self.sound_entry.insert(0, path)

    def create_alert(self):
        # Parse crypto
        combo_val = self.crypto_var.get()
        crypto_id = None
        for k, v in SUPPORTED_CRYPTOS.items():
            if f"{v['symbol']} ({k})" == combo_val:
                crypto_id = k
                break
        if not crypto_id:
            messagebox.showerror("Erreur", "Selectionne une crypto.")
            return

        # Parse value
        try:
            value = float(self.value_entry.get().replace(",", "."))
        except ValueError:
            messagebox.showerror("Erreur", "Entre une valeur numerique valide.")
            return

        if value <= 0:
            messagebox.showerror("Erreur", "La valeur doit etre positive.")
            return

        # Parse variation minutes
        var_minutes = 60
        if self.type_var.get() == "variation":
            try:
                var_minutes = int(self.var_minutes_entry.get())
            except ValueError:
                messagebox.showerror("Erreur", "Entre un nombre de minutes valide.")
                return

        alert = self.manager.add_alert(
            crypto_id=crypto_id,
            alert_type=self.type_var.get(),
            direction=self.dir_var.get(),
            value=value,
            sound_file=self.sound_entry.get(),
            repeat=self.repeat_var.get(),
            variation_minutes=var_minutes,
        )

        symbol = alert["symbol"]
        if alert["alert_type"] == "price":
            dir_txt = "au-dessus de" if alert["direction"] == "above" else "en-dessous de"
            msg = f"Alerte creee: {symbol} {dir_txt} {value} EUR"
        else:
            dir_txt = "hausse" if alert["direction"] == "above" else "baisse"
            msg = f"Alerte creee: {symbol} {dir_txt} de {value}% sur {var_minutes}min"

        messagebox.showinfo("Alerte creee", msg)
        self.value_entry.delete(0, tk.END)
        self.refresh_alerts_tab()

    # ── TAB: MES ALERTES ─────────────────────────────────────────────────

    def build_alerts_tab(self):
        frame = ttk.Frame(self.tab_alerts, style="Dark.TFrame")
        frame.pack(fill=tk.BOTH, expand=True, pady=8)

        hdr = ttk.Frame(frame, style="Dark.TFrame")
        hdr.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(hdr, text="Mes Alertes Actives", style="Header.TLabel").pack(side=tk.LEFT)
        self.alerts_count_label = ttk.Label(hdr, text="", style="Muted.TLabel")
        self.alerts_count_label.pack(side=tk.LEFT, padx=12)

        columns = ("id", "crypto", "type", "direction", "value", "status", "triggered")
        self.alerts_tree = ttk.Treeview(frame, columns=columns, show="headings", height=14)
        self.alerts_tree.heading("id", text="ID")
        self.alerts_tree.heading("crypto", text="Crypto")
        self.alerts_tree.heading("type", text="Type")
        self.alerts_tree.heading("direction", text="Direction")
        self.alerts_tree.heading("value", text="Cible")
        self.alerts_tree.heading("status", text="Statut")
        self.alerts_tree.heading("triggered", text="Declenchee")
        self.alerts_tree.column("id", width=40)
        self.alerts_tree.column("crypto", width=80)
        self.alerts_tree.column("type", width=100)
        self.alerts_tree.column("direction", width=100)
        self.alerts_tree.column("value", width=120)
        self.alerts_tree.column("status", width=80)
        self.alerts_tree.column("triggered", width=80)

        scrollbar = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=self.alerts_tree.yview)
        self.alerts_tree.configure(yscrollcommand=scrollbar.set)
        self.alerts_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Buttons
        btn_frame = ttk.Frame(self.tab_alerts, style="Dark.TFrame")
        btn_frame.pack(fill=tk.X, pady=8, padx=4)
        tk.Button(btn_frame, text="Supprimer la selection", bg=COLORS["red"],
                  fg="white", font=("Segoe UI", 10, "bold"), relief="flat",
                  padx=14, pady=4, cursor="hand2", command=self.delete_selected_alert).pack(side=tk.LEFT, padx=4)
        tk.Button(btn_frame, text="Activer/Desactiver", bg=COLORS["yellow"],
                  fg="black", font=("Segoe UI", 10, "bold"), relief="flat",
                  padx=14, pady=4, cursor="hand2", command=self.toggle_selected_alert).pack(side=tk.LEFT, padx=4)
        tk.Button(btn_frame, text="Rafraichir", bg=COLORS["blue"],
                  fg="white", font=("Segoe UI", 10, "bold"), relief="flat",
                  padx=14, pady=4, cursor="hand2", command=self.refresh_alerts_tab).pack(side=tk.LEFT, padx=4)

        self.root.after(100, self.refresh_alerts_tab)

    def refresh_alerts_tab(self):
        for item in self.alerts_tree.get_children():
            self.alerts_tree.delete(item)

        active_count = sum(1 for a in self.manager.alerts if a["active"])
        self.alerts_count_label.config(text=f"{active_count} active(s) / {len(self.manager.alerts)} total")

        for a in self.manager.alerts:
            if a["alert_type"] == "price":
                type_str = "Prix"
                val_str = f"{a['value']} EUR"
            else:
                type_str = f"Variation ({a.get('variation_minutes', 60)}min)"
                val_str = f"{a['value']}%"

            dir_str = "Hausse" if a["direction"] == "above" else "Baisse"
            status = "Active" if a["active"] else "Inactive"
            tag = "active" if a["active"] else "inactive"

            self.alerts_tree.insert("", tk.END, values=(
                a["id"], a["symbol"], type_str, dir_str, val_str,
                status, a["triggered_count"],
            ), tags=(tag,))

        self.alerts_tree.tag_configure("active", foreground=COLORS["green"])
        self.alerts_tree.tag_configure("inactive", foreground=COLORS["muted"])

    def delete_selected_alert(self):
        sel = self.alerts_tree.selection()
        if not sel:
            messagebox.showwarning("Attention", "Selectionne une alerte d'abord.")
            return
        for s in sel:
            vals = self.alerts_tree.item(s, "values")
            self.manager.remove_alert(int(vals[0]))
        self.refresh_alerts_tab()

    def toggle_selected_alert(self):
        sel = self.alerts_tree.selection()
        if not sel:
            messagebox.showwarning("Attention", "Selectionne une alerte d'abord.")
            return
        for s in sel:
            vals = self.alerts_tree.item(s, "values")
            self.manager.toggle_alert(int(vals[0]))
        self.refresh_alerts_tab()

    # ── TAB: HISTORIQUE ──────────────────────────────────────────────────

    def build_history_tab(self):
        frame = ttk.Frame(self.tab_history, style="Dark.TFrame")
        frame.pack(fill=tk.BOTH, expand=True, pady=8)

        hdr = ttk.Frame(frame, style="Dark.TFrame")
        hdr.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(hdr, text="Historique des Alertes Declenchees", style="Header.TLabel").pack(side=tk.LEFT)
        tk.Button(hdr, text="Rafraichir", bg=COLORS["blue"], fg="white",
                  font=("Segoe UI", 9, "bold"), relief="flat", padx=10, pady=2,
                  cursor="hand2", command=self.refresh_history_tab).pack(side=tk.RIGHT)

        columns = ("time", "crypto", "type", "direction", "target", "actual", "source")
        self.history_tree = ttk.Treeview(frame, columns=columns, show="headings", height=16)
        self.history_tree.heading("time", text="Date/Heure")
        self.history_tree.heading("crypto", text="Crypto")
        self.history_tree.heading("type", text="Type")
        self.history_tree.heading("direction", text="Direction")
        self.history_tree.heading("target", text="Cible")
        self.history_tree.heading("actual", text="Prix Reel")
        self.history_tree.heading("source", text="Source")
        self.history_tree.column("time", width=160)
        self.history_tree.column("crypto", width=70)
        self.history_tree.column("type", width=80)
        self.history_tree.column("direction", width=80)
        self.history_tree.column("target", width=100)
        self.history_tree.column("actual", width=120)
        self.history_tree.column("source", width=100)

        scrollbar = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=self.history_tree.yview)
        self.history_tree.configure(yscrollcommand=scrollbar.set)
        self.history_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.root.after(200, self.refresh_history_tab)

    def refresh_history_tab(self):
        for item in self.history_tree.get_children():
            self.history_tree.delete(item)

        for record in reversed(self.manager.history[-200:]):
            time_str = record.get("triggered_at", "?")
            try:
                dt = datetime.fromisoformat(time_str)
                time_str = dt.strftime("%d/%m/%Y %H:%M:%S")
            except Exception:
                pass

            price_str = f"{record.get('actual_price', 0):,.2f} EUR"
            target_str = str(record.get("target", "?"))
            if record.get("type") == "variation":
                target_str += "%"
            else:
                target_str += " EUR"

            dir_str = "Hausse" if record.get("direction") == "above" else "Baisse"

            self.history_tree.insert("", tk.END, values=(
                time_str, record.get("crypto", "?"), record.get("type", "?"),
                dir_str, target_str, price_str, record.get("source", "?"),
            ))

    # ── MONITORING ENGINE ────────────────────────────────────────────────

    def toggle_monitoring(self):
        if self.monitoring:
            self.monitoring = False
            self.btn_toggle.config(text="Demarrer le monitoring", bg=COLORS["green"])
            self.status_label.config(text="ARRETE", style="Red.TLabel")
        else:
            self.monitoring = True
            self.btn_toggle.config(text="Arreter le monitoring", bg=COLORS["red"])
            self.status_label.config(text="EN COURS...", style="Green.TLabel")
            self.monitor_thread = threading.Thread(target=self.monitor_loop, daemon=True)
            self.monitor_thread.start()

    def monitor_loop(self):
        """Background loop that checks prices and triggers alerts."""
        while self.monitoring:
            try:
                # Get all crypto IDs that have active alerts
                active_ids = list(set(
                    a["crypto_id"] for a in self.manager.alerts if a["active"]
                ))
                if not active_ids:
                    time.sleep(CHECK_INTERVAL)
                    continue

                prices = self.fetcher.get_prices(active_ids)
                triggered = self.manager.check_alerts(prices, self.fetcher)

                for alert, record in triggered:
                    symbol = alert["symbol"]
                    price = record["actual_price"]

                    if alert["alert_type"] == "price":
                        dir_txt = "au-dessus" if alert["direction"] == "above" else "en-dessous"
                        title = f"{symbol} a atteint {price:,.2f} EUR !"
                        msg = f"{symbol} est {dir_txt} de {alert['value']} EUR\nPrix actuel: {price:,.2f} EUR\nSource: {record['source']}"
                    else:
                        dir_txt = "hausse" if alert["direction"] == "above" else "baisse"
                        title = f"{symbol} - Variation detectee !"
                        msg = f"{symbol} en {dir_txt} de {alert['value']}%+\nPrix actuel: {price:,.2f} EUR\nSource: {record['source']}"

                    self.notifier.notify(title, msg, alert.get("sound_file", ""))

                # Update UI from main thread
                self.root.after(0, self.refresh_prices)
                self.root.after(0, self.refresh_alerts_tab)
                self.root.after(0, self.refresh_history_tab)

            except Exception as e:
                print(f"[Monitor Error] {e}")

            time.sleep(CHECK_INTERVAL)


# ─── MAIN ────────────────────────────────────────────────────────────────────

def main():
    root = tk.Tk()

    # Set dark title bar on Windows 10/11
    try:
        from ctypes import windll
        root.update()
        DWMWA_USE_IMMERSIVE_DARK_MODE = 20
        hwnd = windll.user32.GetParent(root.winfo_id())
        windll.dwmapi.DwmSetWindowAttribute(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, byref(c_int(1)), sizeof(c_int))
    except Exception:
        pass

    app = CryptoAlertApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
