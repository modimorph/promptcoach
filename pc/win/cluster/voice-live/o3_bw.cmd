@echo off
cd /d C:\cluster\voice-live
set VL_ROOT=C:
for %%t in (4 2 6) do venv\Scripts\python.exe bench_engine.py cpu %%t > logs\bench_win_%%t.log 2>&1
