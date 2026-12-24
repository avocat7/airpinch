import ctypes, sys, time, threading
from ctypes import wintypes
import airpinch
pos=[]
def watch():
    p=wintypes.POINT(); time.sleep(10); end=time.time()+10
    while time.time()<end:
        ctypes.windll.user32.GetCursorPos(ctypes.byref(p)); pos.append((p.x,p.y)); time.sleep(.004)
    ctypes.windll.user32.PostMessageW(ctypes.windll.user32.FindWindowW(None,"airpinch"),0x0010,0,0)
threading.Thread(target=watch,daemon=True).start()
o=airpinch.open_camera
def oc(*a):
    t=time.perf_counter(); c=o(*a); print("T airpinch camera",c and (c.getBackendName(),c.get(3),c.get(4)),f"{time.perf_counter()-t:.2f}s",flush=True); return c
airpinch.open_camera=oc
sys.argv=["airpinch.py"]; airpinch.main()
xs=[a for a,_ in pos]; print("T REAL cursor x",min(xs),max(xs),"moves/s",sum(a!=b for a,b in zip(pos,pos[1:]))/10)
