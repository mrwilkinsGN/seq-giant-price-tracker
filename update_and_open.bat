@echo off
setlocal
cd /d "%~dp0"
echo ============================================================
echo   Giant Noosa - SEQ Competitor Bike Price Tracker
echo   Updating live prices across all 8 SEQ Giant retailers...
echo ============================================================
python scripts\fetch_prices.py
if errorlevel 1 (
    echo.
    echo [WARNING] Scrape encountered an error. Opening cached dashboard...
)
echo.
echo Starting local web server at http://localhost:8765 ...
start "" "http://localhost:8765"
python -m http.server 8765 --directory public
