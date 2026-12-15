# Monetry Terminal

NSE market dashboard that runs on **your own computer**, fetches **public** data, and does every calculation locally. Live order-flow board, F&O heatmap, sector map, swing backtests, options order flow (OI change, PCR, Max Pain, depth) and paper trades — with **your own free Angel One SmartAPI** for real-time ticks when you want them.

> **Educational software, not investment advice.** Patterns, backtests and notes are produced by fixed rules from public/broker data and may be wrong or delayed. Backtests are not promises. You are responsible for every trade you take.

<p align="center">
  <a href="https://monetry.in/"><img src="https://img.shields.io/badge/Website-monetry.in-0ea5e9?style=for-the-badge&logo=globe&logoColor=white" alt="Website: monotery.in"></a>
  <a href="https://t.me/monetryalertmonth"><img src="https://img.shields.io/badge/Telegram-%40monetryalertmonth-229ED9?style=for-the-badge&logo=telegram&logoColor=white" alt="Telegram: @monetryalertmonth"></a>
  <a href="#quick-start-no-coding-needed"><img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.10+"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-green?style=for-the-badge" alt="License: MIT"></a>
</p>

![Monetry Terminal — live](docs/screenshots/terminal-live.png)

## 🌐 Website & Community

|  |  |
|---|---|---|
| 🌐 **Website** | [monetry.in](https://monetry.in/) — official Monetry website |
| ✈️ **Telegram** | [@monetryalertmonth](https://t.me/monetryalertmonth) — market updates, terminal updates & community discussion |

## What's inside
- **Order Flow Board** — bulls vs bears breadth, through-the-day flow, strongest/weakest stocks
- **Smart Money** — every F&O stock's move since open, waterfall, structure (BOS / order blocks / FVG / liquidity), replay any saved day minute-by-minute
- **F&O Heatmap + Sector Map** — which sectors beat Nifty today/week/month, drill into a sector and its stocks, plain-language research note under every stock
- **Options Order Flow** (`/fno-flow.html`) — per-strike OI change vs day open, buildup labels (Long Buildup / Short Covering / Short Buildup / Long Unwinding), PCR, Max Pain, resistance/support from Angel One option chain, CE/PE premium charts and bid/ask depth
- **Swing Lab** — backtest of 23 swing strategies on 5 years of daily data that **you run yourself**, plus a radar of forming setups
- **Paper trades + watchlist** in the terminal (simulated, no orders ever placed)

![F&O Order Flow page](docs/screenshots/fno-order-flow.png)

## Quick start (no coding needed)
**You do not need any paid account.** The dashboard works immediately on free delayed public data (Yahoo Finance + NSE website).

**What you need:** Python 3.10+ ([python.org](https://www.python.org/downloads/) — on Windows tick **"Add python.exe to PATH"**), an internet connection, ~1 GB free disk, 10–20 minutes first setup (it downloads ~5 years of daily prices).

**Windows**
1. Download/zip this repo and extract it.
2. Open the extracted folder and double-click **`install.bat`** (keep the window open; first run takes 10–20 min).
3. Double-click **`run.bat`** → the dashboard opens at **http://localhost:8810**
   - Monetry Terminal: http://localhost:8810/terminal.html
   - F&O Order Flow: http://localhost:8810/fno-flow.html

**Mac / Linux**
```bash
bash install.sh
bash run.sh
```

No coding needed after that — prices update on their own. Re-run `install.bat` / `bash install.sh` any time to refresh history and re-run the backtest.

## Live prices: free delayed data, or your own Angel One API (free, real-time)
At the top of the dashboard you can switch the price source any time:

| | Free public data (default) | Your own Angel One SmartAPI |
|---|---|---|
| Account needed | None | A free Angel One demat account (SmartAPI itself is **free of cost, including historical data** — Angel One's own FAQ) |
| Freshness | Delayed by seconds to ~1 minute | Tick-by-tick, pushed 4×/second |
| Coverage | Everything on the page | ~500 stocks + Nifty, Bank Nifty, Fin Nifty, Midcap Select, Sensex on one connection |
| Also gives you | — | Option chain (greeks/IV/LTP/OI/depth), premium candles, OI-change flow |

Other brokers' data APIs (e.g. Dhan Data API, Zerodha Kite Connect) are **paid subscriptions**, so they are not included — Angel One SmartAPI is the free real-time option here.

### Getting Angel One keys (about 5 minutes, free)
1. Log in at [smartapi.angelone.in](https://smartapi.angelone.in/) with your Angel One client code (sign up there once if asked).
2. **My Apps → Create an App** → choose **Market Feeds API**, any name, redirect URL `https://127.0.0.1`, save. Copy the **API key**.
3. Open [smartapi.angelone.in/enable-totp](https://smartapi.angelone.in/enable-totp), enter client ID + PIN + OTP, and copy the **text key shown under the QR code** ("Can't Scan? Copy the key") — that is your **TOTP secret**.
4. In Monetry Terminal, click **"Your own Angel One API"** at the top, paste API key, client code, MPIN and TOTP secret → **Test & save**.

Your keys are checked with a real Angel One login before anything is saved, then stored **only on your computer** in `data/settings.json` (git-ignored, never uploaded). The backend re-logins automatically each morning (tokens expire at midnight) using your MPIN + locally generated TOTP — no daily OTP typing. The app only **reads** market data; it never places orders. Switch back to free data or delete your keys from the same panel any time.

> ⚠️ Never share your API key / MPIN / TOTP secret in chats, issues or commits. If they leak, change your MPIN and regenerate the TOTP key at Angel One.

## Deploying on a VPS
1. Clone/download this repo on the server, run `bash install.sh` (creates a venv and installs deps), fill Angel keys in the dashboard UI once (step 4 above).
2. Run it as a service (systemd example: `ExecStart=<repo>/.venv/bin/python app.py`, `Restart=always`, bind **127.0.0.1 only**).
3. Put a reverse proxy (nginx) or Cloudflare Tunnel in front for HTTPS. Keep the app ports (8810) off the public internet — settings changes are localhost-guarded, but the dashboard is meant for your own use.

## Screenshots
| | |
|---|---|
| ![Terminal dummy preview](docs/screenshots/terminal-dummy.png)<br><sub>Terminal with dummy data (no server needed — everything works even offline as a preview concept)</sub> | ![Chart page](docs/screenshots/chart-page.png)<br><sub>Chart page with the full chart app embedded</sub> |

## Notes on components
- Chart engine files (`web/mws/`) are a **personal-use licensed component** and are therefore **not included** in this public build. The terminal's chart panel shows a note in that case. For your own personal use you can add the engine files yourself, or run the full chart app separately and use the "Full Monetry Chart" mode.
- This codebase is MIT licensed (see `LICENSE`, kept in the repo root as required). Third-party data sources (Yahoo, NSE, Angel One) are governed by their own terms — check them before any commercial use.

## License
MIT for this codebase — see [`LICENSE`](LICENSE). Educational software, not investment advice.

**Website:** [monetry.in](https://monetry.in/) · **Telegram:** [@monetryalertmonth](https://t.me/monetryalertmonth)
