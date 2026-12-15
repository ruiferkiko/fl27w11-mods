# Claude 10 Dec 2026: video-only USM muxer built from an existing led_*.usm as template (header chunks reused).
import struct,sys,re
def parse(d):
    p=0;out=[]
    while p<len(d):
        sig=d[p:p+4];sz=struct.unpack('>I',d[p+4:p+8])[0]
        out.append((p,sig,sz,d[p+8:p+8+sz]));p+=8+sz
    return out
def payload(body):
    off=body[1];pad=struct.unpack('>H',body[2:4])[0]
    return body[off:len(body)-pad]
def split_pics(m1v):
    # split at picture start codes; sequence/gop headers go with the next picture
    pos=[m.start() for m in re.finditer(b'\x00\x00\x01[\x00\xb3\xb8]',m1v)]
    starts=[];prev_pic=True
    i=0
    units=[]
    cur=None
    for p in pos:
        code=m1v[p+3]
        if code==0x00:
            if cur is None: cur=p
            units.append((cur,p)); # placeholder, fixed below
            cur=None
        else:
            if cur is None: cur=p
    # simpler: rebuild
    groups=[];start=0
    pic_pos=[p for p in pos if m1v[p+3]==0x00]
    # unit boundaries: start of (b3|b8 sequence preceding a picture) else picture start
    bounds=[]
    for k,p in enumerate(pic_pos):
        b=p
        # walk back over directly preceding b3/b8 headers
        prevp=pic_pos[k-1] if k else -1
        hs=[q for q in pos if q<p and q>prevp and m1v[q+3] in (0xb3,0xb8)]
        if hs: b=min(hs)
        bounds.append(b)
    bounds.append(len(m1v))
    return [m1v[bounds[i]:bounds[i+1]] for i in range(len(pic_pos))]
def chunk(sig,hdr_fixed,data):
    pad=(-(32+len(data)))%32
    body=bytearray(hdr_fixed);body[2:4]=struct.pack('>H',pad)
    body+=data+b'\x00'*pad
    return sig+struct.pack('>I',len(body))+bytes(body)
def mux(template,m1v_path,out):
    t=open(template,'rb').read();ch=parse(t)
    head=b''.join(t[p:p+8+sz] for p,sig,sz,b in ch if sig==b'CRID' or b[7]!=0 and True)  # placeholder
    # header = everything before first data chunk (type 0); tail = chunks after last data chunk
    idx=[i for i,(p,s,sz,b) in enumerate(ch) if s==b'@SFV' and b[7]==0]
    first,last=idx[0],idx[-1]
    head=t[:ch[first][0]]
    tail=t[ch[last][0]+8+ch[last][2]:]
    pics=split_pics(open(m1v_path,'rb').read())
    rate=struct.unpack('>I',ch[first][3][12:16])[0]
    o=bytearray(head)
    for n,pc in enumerate(pics):
        h=bytearray(ch[first][3][:24]);h[8:12]=struct.pack('>I',n*100);h[12:16]=struct.pack('>I',rate)
        o+=chunk(b'@SFV',h,pc)
    o+=tail
    open(out,'wb').write(o);return len(pics),len(head),len(tail)
if __name__=='__main__':
    print(mux(*sys.argv[1:4]))
