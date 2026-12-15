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
