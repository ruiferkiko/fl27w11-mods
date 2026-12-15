import sys,os,subprocess,numpy as np
sys.path.insert(0,'/tmp/led')
from PIL import Image
from usm_mux import mux
U='/mnt/user-data/uploads/';D=U+'FL27Tools/Tondela/4-placas-LED/'
G=lambda n:D+'Gemini_Generated_Image_'+n+'.jpeg'
P4='4n60324n60324n60';PT='t9tl7ot9tl7ot9tl';LB='vujfouvujfouvujf'
def crop(f,y0,y1): return Image.open(f).convert('RGB').crop((0,y0,Image.open(f).width,y1+1))
B1=crop(U+'1efbbde0-Corte_de_Campe_o__Tondela_em_Festa.png',231,547)
B2=crop(U+'91004b67-Faixa_Tondela__Corte_com_Estilo-3.png',242,477)
B3=crop(U+'4b8516dc-Emblema_Tondela_Barber_Shop-2.png',235,485)
B4=crop(D+'42200734-dd02-4a64-b893-14426cb64a9e.png',45,332)
B5=crop(D+'42200734-dd02-4a64-b893-14426cb64a9e.png',396,683)
L=lambda n:Image.open(n).convert('RGB')
order=[B1,L(G(P4+' (1)')),L(G(P4+' (2)')),L(G(LB+' (3)')),B2,L(G(P4+' (3)')),L(G(P4+' (4)')),L(G(LB+'')),B3,
 L(G(P4+' (5)')),L(G(PT+' (1)')),L(G(LB+' (1)')),B4,L(G(PT+' (2)')),L(G(PT+' (4)')),L(G(P4+' (7)')),B5,
 L(G(PT+' (9)')),L(G(P4+' (6)')),L(G(LB+' (2)'))]
TW,TH=388,48
def tile(im):
    s=min(TW/im.width,TH/im.height);w,h=max(1,round(im.width*s)),max(1,round(im.height*s))
    r=im.resize((w,h),Image.LANCZOS)
    a=np.asarray(r);edge=np.concatenate([a[0],a[-1],a[:,0],a[:,-1]]).mean(0).astype(np.uint8)
    t=Image.new('RGB',(TW,TH),tuple(int(v) for v in edge));t.paste(r,((TW-w)//2,(TH-h)//2));return t
tiles=[tile(i) for i in order]
Lw,SEG,N=1552,150,3000
bands=[np.tile(np.asarray(t),(1,4,1)).astype(np.float32) for t in tiles]
def frame(n):
    k=n%SEG;a=bands[(n//SEG)%len(bands)]
    x=k*14-200;g=np.clip(1-np.abs(np.arange(Lw)[None,:]-x)/110.0,0,1)[...,None]*0.25
    a=a*(1-g)+255*g
    if k<6:a=a*(k/6.0)
    s=Image.fromarray(np.clip(a,0,255).astype(np.uint8))
    fr=Image.new('RGB',(1024,96));fr.paste(s.crop((0,0,1024,48)),(0,0));fr.paste(s.crop((1024,0,Lw,48)),(0,48));return fr
m1v='/tmp/led/out/tondela.m1v'
enc=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','1024x96','-r','25','-i','-','-c:v','mpeg1video','-q:v','3','-g','13','-bf','0','-r','25','-f','mpeg1video',m1v],stdin=subprocess.PIPE)
for n in range(N):
    f=frame(n);enc.stdin.write(f.tobytes())
enc.stdin.close();enc.wait()
print(mux(U+'FL27Tools/adboards_new/content/competition-adboards/led_por.usm',m1v,'/tmp/led/out/led_tondela.usm'))
# preview: unfolded bands of all 20 boards, 4 per row group
rows=[Image.fromarray(b[:,:1552].astype(np.uint8)) for b in bands]
sh=Image.new('RGB',(1552,52*len(rows)),(20,20,20))
for i,r in enumerate(rows): sh.paste(r,(0,i*52))
sh.save('/tmp/led/out/preview_faixas.png')
