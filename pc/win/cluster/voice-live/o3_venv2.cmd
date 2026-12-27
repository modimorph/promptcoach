@echo off
cd /d C:\cluster\voice-live
C:\Users\user\.local\bin\uv.exe pip install --python venv\Scripts\python.exe --index-url https://download.pytorch.org/whl/cpu torch==2.8.0 > logs\venv_install.log 2>&1
C:\Users\user\.local\bin\uv.exe pip install --python venv\Scripts\python.exe pocket-tts==4.0.1 uvicorn==0.54.0 fastapi==0.150.0 websockets==17.3 >> logs\venv_install.log 2>&1
venv\Scripts\python.exe -c "import torch, pocket_tts, uvicorn, websockets; print('ok', torch.__version__)" >> logs\venv_install.log 2>&1
