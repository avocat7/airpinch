import ctypes, sys, time, threading, urllib.request
from ctypes import wintypes
import cv2, numpy as np
import airpinch, out_win
print("displays", out_win.displays())
t0=time.perf_counter(); cap=airpinch.open_camera(0,1280,720)
print("CAMERA", cap and cap.getBackendName(), cap and (cap.get(3),cap.get(4)), f"{time.perf_counter()-t0:.2f}s", cap and cap.read()[0])
if cap: cap.release()
urllib.request.urlretrieve("https://storage.googleapis.com/mediapipe-assets/pointing_up.jpg","h.jpg")
img=cv2.imread("h.jpg"); print(img.shape)
s=600/img.shape[0]; img=cv2.resize(img,None,fx=s,fy=s)
start=time.perf_counter()
class Fake:
    def read(self):
        time.sleep(1/30); t=time.perf_counter()-start
        f=np.full((720,1280,3),200,np.uint8); x=int(640-img.shape[1]/2+250*np.sin(t))
        x=max(0,min(1280-img.shape[1],x)); f[60:660,x:x+img.shape[1]]=img
        return True,f
    def release(self): pass
airpinch.open_camera=lambda *a: Fake()
pos=[]
def watch():
    p=wintypes.POINT()
    time.sleep(4)
    end=time.time()+10
    while time.time()<end:
        ctypes.windll.user32.GetCursorPos(ctypes.byref(p)); pos.append((p.x,p.y)); time.sleep(.004)
    h=ctypes.windll.user32.FindWindowW(None,"airpinch"); print("window",h)
    ctypes.windll.user32.PostMessageW(h,0x0010,0,0)   # the X button
threading.Thread(target=watch,daemon=True).start()
sys.argv=["airpinch.py","--log","log.txt"]
airpinch.main()
print("closed with X")
lines=open("log.txt").read().splitlines(); print(len(lines),lines[60:63],lines[-1])
xs=[a for a,_ in pos]; n=sum(a!=b for a,b in zip(pos,pos[1:]))
print("cursor x range",min(xs),max(xs),"moves/s",n/10,"frames",len(lines))
assert max(xs)-min(xs)>200
