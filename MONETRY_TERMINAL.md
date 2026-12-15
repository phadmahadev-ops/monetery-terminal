# Monetry Terminal (add-on)

**Website:** [monetry.in](https://monetry.in/) · **Telegram:** [@monetryalertmonth](https://t.me/monetryalertmonth)

`web/terminal.html` — Monetry backend ke upar ek original dark terminal UI.
Copy-style light dashboard ke bajaye Monetry brand (navy `#060b18`, cyan accents,
Space Grotesk + JetBrains Mono) ke saath alag layout: order-flow board center me,
chart + tape side me, neeche heatmap / sector lean / scanner / paper trades.

## Kaise chalega (2 modes, auto-detect)

| Mode | Kab | Data |
|---|---|---|
| **LIVE** | Jab page real app se khule — `http://localhost:8810/terminal.html` | Angel One feed (`/api/rt/status`, `/api/rt/stream` SSE ticks) + Smart Money snapshot (`/api/sm/live`, ~218 F&O stocks) + Yahoo candles (`/api/sm/chart`) |
| **DUMMY** | Jab page static preview se khule (`:8821/web/terminal.html`) ya API na mile | Built-in dummy dataset — top pe `DUMMY PREVIEW` badge dikhta hai |

Real app (`http://localhost:8810`) ke top bar me **"⬢ Monetry Terminal →"** link bhi add hai.

## Add-ons (original repo me nahi the)

- **Order Flow Board** — bulls/bears breadth diverging bar + through-the-day Nifty path + strongest/weakest cards (source: `/api/sm/live`)
- **Live Tape** — Angel SSE ticks ka time & sales stream, pause/resume ke saath
- **Chart + VWAP** — 1m/5m/15m/1d candles; VWAP derived hai: `Σ(typical×vol)÷Σvol`, volume ho to; warna cumulative close-average fallback (chart pe label dikhta hai)
- **MWS Pro Chart** (Monetry chart engine) — TradingView-style engine embedded hai (`web/mws/core/*` + `web/mws/indicators/*`, MIT): zoom/pan, crosshair OHLC, volume pane, EMA 20/50, session VWAP bands, RSI, Bollinger toggles. Data wahi `/api/sm/chart` (live) ya dummy candles se aata hai, aur kisi bhi symbol click pe upar wale chart ke saath auto-sync hota hai. Full MWS app alag run karo to http://127.0.0.1:8860 pe bhi khulta hai (panel me link hai)
- **Price Ladder** — LTP ke aas-paas levels; quantities **simulated** hain (depth is feed ka hissa nahi — UI pe clearly likha hai)
- **Heatmap** — saare loaded stocks, equal-size grid, rang = day %
- **Sector Lean** — sectors vs Nifty; Today/1W/1M/3M (live mode me `/api/horizon?range=…`, dummy mode me built-in dataset)
- **Momentum Scanner** — day % thresholds pe derived signal (Strong ≥+3% … Strong Bearish <−3%), rule UI pe likha hai
- **Market Mood gauge** — derived: advances ÷ (advances+declines)
- **Watchlist** — browser localStorage me save
- **Paper Trades** — BUY/SELL simulated positions with live-marked P&L (qty input). **Asli orders kabhi nahi lagte.**
- **Ctrl+K / search** — symbol jump, Enter = chart load
- IST clock + market open/closed badge (9:15–15:30 Mon–Fri, live mode me feed state priority)

## Note
Ye educational tool hai, investment advice nahi. Monetry Terminal apna backend hai — saare features isi me hain. Keys backend me hi rehti hain
(`data/settings.json`); terminal page kabhi key nahi dekhta, sirf public status
(`mode/state/subscribed/ticks`) padhta hai.
