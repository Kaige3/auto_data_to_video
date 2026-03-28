@echo off
echo Starting VideoFactory Pipeline...

start "VideoFactory-Extract" cmd /k "python fast_extract.py"
start "VideoFactory-Download" cmd /k "python safe_downloader.py"
start "VideoFactory-ASR" cmd /k "python asr_extractor.py"

echo All services started!
pause
