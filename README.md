# Giant Noosa — SEQ Competitor Bike Price & RRP Discount Tracker

An in-browser price intelligence dashboard built for **Giant Noosa** to track daily Giant & Liv complete bike and frameset pricing, percentage discounts off official Australian RRP, and per-size stock availability across all **8 core South East Queensland Giant retailers**:

1. **Giant Noosa** (`giantnoosa.com.au`) — *Home / Reference Store*
2. **Giant Sunshine Coast** (`giantsunshinecoast.com.au` — Mooloolaba)
3. **Giant North Lakes** (`giantnorthlakes.com.au`)
4. **Giant Lutwyche / Bikeline** (`bikeline.com.au` — Lutwyche, Darra, Ipswich, Toowoomba)
5. **Giant Brisbane** (`giantbrisbane.com.au` — North Quay)
6. **Giant Indooroopilly** (`giantindooroopilly.com.au`)
7. **Giant Bayside** (`giantbayside.com.au` — Tingalpa)
8. **Giant Gold Coast / Nerang** (`giantgoldcoast.com.au` — Ashmore)

---

## Features

- **Instant Model + Size Search**: Type a model name (`TCR Advanced Pro 1`, `Reign E+`, `Defy`) or type **model + size together** (`TCR Advanced Pro 1 ML`, `Trance X L`, `Avail S`), or click any **Size Filter Pill** (`XXS` through `XXL`, `12"`–`26"`, `One Size`).
- **True Per-Size Pricing & Stock**: Filtering by a size switches every store column to show that **exact size's price, `% off RRP`, and live In-Stock vs Sold-Out status** (so sold-out clearance sizes don't masquerade as active competitor stock).
- **"Undercutting Noosa" Toggle**: One-click morning briefing showing every model/size where a rival SEQ shop currently has in-stock inventory priced lower than Giant Noosa.
- **Full Size-by-Size Breakdown Modal**: Click any bike row to compare all frame sizes across all 8 SEQ stores in one matrix, with direct 1-click links to open each retailer's product page.
- **Zero External Dependencies**: Scraper (`scripts/fetch_prices.py`) uses pure Python 3 standard library; web app (`public/`) is static HTML/CSS/JS.

---

## Option 1: Cloud-Hosted + Automatic 6:00 AM AEST Morning Update (Recommended)

This project includes [`.github/workflows/daily-scrape.yml`](.github/workflows/daily-scrape.yml), which runs automatically every morning at **6:00 AM AEST** (`20:00 UTC`), scrapes all 8 SEQ Giant dealers, commits the updated snapshot, and deploys the live browser app to **GitHub Pages** — accessible from any shop counter PC, phone, or tablet without leaving a computer turned on.

### 3-Minute Setup on GitHub

1. Create a new GitHub repository (e.g. `seq-giant-price-tracker`) and push this folder:
   ```powershell
   git init -b main
   git add .
   git commit -m "Initial SEQ Giant & Liv price tracker"
   git remote add origin https://github.com/<YOUR_USERNAME>/seq-giant-price-tracker.git
   git push -u origin main
   ```
2. In your GitHub repo, go to **Settings → Pages** and under **Build and deployment → Source**, select **GitHub Actions**.
3. Go to the **Actions** tab and click **Daily SEQ Giant Price Sync & Deploy (6am AEST) → Run workflow** once to publish immediately. After that, it updates automatically every morning at **6:00 AM AEST**!

> **Note:** Keep the repository **Public** if using GitHub Free so GitHub Pages hosting is free (or Private if you have GitHub Pro/Team). All data scraped is already public retail pricing.

---

## Option 2: Run Locally on Windows

- **Open dashboard immediately (using latest scraped data):**
  Double-click [`open_dashboard.bat`](open_dashboard.bat) (opens `http://localhost:8765`).
- **Fetch fresh live prices right now & open dashboard:**
  Double-click [`update_and_open.bat`](update_and_open.bat) (takes ~65 seconds to scrape all 8 stores).
- **Optional local Windows daily 6:00 AM task:**
  ```powershell
  powershell -ExecutionPolicy Bypass -File .\scripts\install_daily_windows_task.ps1
  ```
