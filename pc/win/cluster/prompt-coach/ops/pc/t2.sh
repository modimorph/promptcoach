source ~/ft/bin/activate
python -m pip --version 2>&1 | head -1; command -v uv; ls ~/.local/bin 2>/dev/null | head; ls ~/ft/bin | head -30 | tr '\n' ' '; echo
cat ~/ft/pyvenv.cfg
/mnt/c/Windows/System32/curl.exe --version | head -1
/mnt/c/Windows/System32/curl.exe -sS --interface 192.168.200.2 -o /dev/null -w '%{http_code} %{size_download}\n' https://pypi.org/pypi/gguf/json
