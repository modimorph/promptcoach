import sys, time
sys.path.insert(0, r"C:\cluster\voice-improve\capture")
from vi_client import CAP
CAP.event("rw", "v4tC-win", input="a", output="b", src="test")
CAP.touch_live()
time.sleep(1.5)
print("sent", CAP.sent, "dropped", CAP.dropped)
