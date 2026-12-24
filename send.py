import cv2, numpy as np, pyvirtualcam, time, urllib.request, sys
urllib.request.urlretrieve("https://storage.googleapis.com/mediapipe-assets/victory.jpg","h.jpg")
img=cv2.imread("h.jpg"); s=600/img.shape[0]; img=cv2.resize(img,None,fx=s,fy=s)[:,:,::-1]
with pyvirtualcam.Camera(width=1280,height=720,fps=30) as c:
    print("T sender",c.device,flush=True); t0=time.time()
    while time.time()-t0<150:
        x=int(640-img.shape[1]/2+250*np.sin(time.time()-t0)); x=max(0,min(1280-img.shape[1],x))
        f=np.full((720,1280,3),200,np.uint8); f[60:660,x:x+img.shape[1]]=img; c.send(f); c.sleep_until_next_frame()
