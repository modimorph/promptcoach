#!/bin/bash
export PATH=/opt/homebrew/bin:/usr/bin:/bin:$PATH
exec /usr/bin/nice -n 19 /Users/user/miniforge3/bin/python3 "$(dirname "$0")/mic_push.py" "$@"
