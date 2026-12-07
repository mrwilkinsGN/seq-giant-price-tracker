@echo off
setlocal
cd /d "%~dp0"
echo Starting Giant Noosa SEQ Price Tracker at http://localhost:8765 ...
start "" "http://localhost:8765"
python -m http.server 8765 --directory public
