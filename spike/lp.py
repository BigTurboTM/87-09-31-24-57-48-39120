import struct,sys
f=open(sys.argv[1],"rb")
f.seek(512); h=f.read(92); assert h[:8]==b"EFI PART"
lba,=struct.unpack_from("<Q",h,72); n,sz=struct.unpack_from("<II",h,80)
f.seek(lba*512); t=f.read(n*sz); sup=None
for i in range(n):
    e=t[i*sz:(i+1)*sz]; a,b=struct.unpack_from("<QQ",e,32); name=e[56:128].decode("utf-16le").rstrip("\0")
    if a: print("gpt",name,a*512,(b-a+1)*512)
    if name=="super": sup=a*512
f.seek(sup+4096+8192); m=f.read(65536*3)
assert struct.unpack_from("<I",m,0)[0]==0x414C5030
hs,=struct.unpack_from("<I",m,8)
d=[struct.unpack_from("<III",m,80+12*i) for i in range(2)]
P=[];E=[]
o,c,s=d[0]
for i in range(c):
    q=hs+o+i*s; P.append((m[q:q+36].rstrip(b"\0").decode(),*struct.unpack_from("<IIII",m,q+36)))
o,c,s=d[1]
for i in range(c): E.append(struct.unpack_from("<QIQI",m,hs+o+i*s))
for name,attr,first,num,g in P:
    if not num: continue
    ex=E[first:first+num]; print("lp",name,[(sup+x[2]*512,x[0]*512) for x in ex])
    if name in sys.argv[2:]:
        with open(name+".img","wb") as out:
            for x in ex:
                f.seek(sup+x[2]*512); left=x[0]*512
                while left: b=f.read(min(left,1<<24)); out.write(b); left-=len(b)
