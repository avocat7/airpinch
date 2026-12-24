import cv2, time, os
print([ (cv2.videoio_registry.getBackendName(b)) for b in cv2.videoio_registry.getCameraBackends()])
def t(name, api, props):
    t0=time.perf_counter(); c=cv2.VideoCapture(0,api); o=c.isOpened(); sets=[c.set(*p) for p in props]
    r=[]
    for _ in range(5):
        ok,f=c.read(); r.append((ok, None if f is None else f.shape, None if f is None else round(float(f.mean()),1)))
    n=0;t1=time.perf_counter()
    while o and r[-1][0] and time.perf_counter()-t1<2: n+=c.read()[0]
    print("T",name,"open",o,"sets",sets,r[0],r[-1],"fps",n/2,f"{time.perf_counter()-t0:.2f}s",flush=True); c.release()
M=(cv2.CAP_PROP_FOURCC,cv2.VideoWriter_fourcc(*"MJPG")); S=[(3,1280),(4,720),(5,60)]
for a,n in ((cv2.CAP_DSHOW,"DSHOW"),(cv2.CAP_MSMF,"MSMF")):
    t(n+" plain",a,[]); t(n+" size",a,S[:2]); t(n+" size+fps",a,S); t(n+" mjpg",a,[M]+S)
import airpinch
c=airpinch.open_camera(0,1280,720); print("T open_camera",c and c.getBackendName())
