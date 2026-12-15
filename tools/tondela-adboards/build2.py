import sys,os,subprocess,struct,numpy as np
sys.path.insert(0,'/tmp/led')
from tiles_mod import tiles
from PIL import Image
from usm_mux import parse
Lw=1552;SEG=96
bands=[np.tile(np.asarray(t),(1,4,1)).astype(np.float32)*0.92 for t in tiles]
def board(n_board,k):
    a=bands[n_board]
    x=k*16-200;g=np.clip(1-np.abs(np.arange(Lw)[None,:]-x)/110.0,0,1)[...,None]*0.12
    a=a*(1-g)+255*g
    if k<6:a=a*(k/6.0)
    s=Image.fromarray(np.clip(a,0,255).astype(np.uint8))
    fr=Image.new('RGB',(1024,96));fr.paste(s.crop((0,0,1024,48)),(0,0));fr.paste(s.crop((1024,0,Lw,48)),(0,48));return fr.tobytes()
SRC='/tmp/por/p.m1v'
dec=subprocess.Popen(['ffmpeg','-v','error','-i',SRC,'-f','rawvideo','-pix_fmt','rgb24','-'],stdout=subprocess.PIPE)
m1v='/tmp/por/tondela_por.m1v'
enc=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','1024x96','-r','24','-i','-','-c:v','mpeg1video','-q:v','2','-g','12','-bf','0','-r','24','-f','mpeg1video',m1v],stdin=subprocess.PIPE)
FS=1024*96*3;N=8356;nb=len(bands);gap=N//nb
n=0;b=0;out=0
while True:
    buf=dec.stdout.read(FS)
    if len(buf)<FS:break
    enc.stdin.write(buf);n+=1;out+=1
    if n%gap==0 and b<nb:
        for k in range(SEG): enc.stdin.write(board(b,k));out+=1
        b+=1
enc.stdin.close();enc.wait();print('orig',n,'boards',b,'total',out)
