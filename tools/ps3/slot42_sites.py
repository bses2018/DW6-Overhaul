import re,sys,struct,glob
sys.stdout.reconfigure(encoding='utf-8')
exe,repo,src=sys.argv[1:4]
d=open(exe,'rb').read()
pe=struct.unpack_from('<I',d,0x3c)[0]; n=struct.unpack_from('<H',d,pe+6)[0]; o=pe+24+struct.unpack_from('<H',d,pe+20)[0]
secs=[]
for i in range(n):
    vs,va,rs,rp=struct.unpack_from('<4I',d,o+40*i+8); secs.append((0x400000+va,max(vs,rs),rp,rs))
def rd(v,k):
    for a,s,p,r in secs:
        if a<=v<a+s: 
            q=v-a
            return d[p+q:p+q+k] if q+k<=r else None
t=open(repo+'/src/addr/profiles/profile_en_menghuo.h',encoding='utf-8').read()
cur=None; sites=[]
for l in t.splitlines():
    m=re.search(r'(k_en_mh_\w+)\[\]',l)
    if m: cur=m[1]
    m=re.match(r'\s*\{ 0x([0-9A-F]+)u, \{([^}]*)\},\s*(\d+),\s*(\d+),\s*0x([0-9A-F]+)u \}',l)
    if m:
        b=bytes(int(x,16) for x in re.findall(r'0x([0-9A-F]+)',m[2])); sites.append((cur,int(m[1],16),b,int(m[3]),int(m[4]),int(m[5],16),l.split('/*')[-1].strip(' */')))
bad=[s for s in sites if rd(s[1],s[3])!=s[2][:s[3]]]
from collections import Counter
print(len(sites),Counter(s[0] for s in sites),'mismatch',len(bad))
for s in bad: print(hex(s[1]),s[2].hex(),rd(s[1],s[3]),s[6])
# single hooks of the menghuo block
p=open(repo+'/src/addr/profiles/profile_en.c',encoding='utf-8').read()
i=p.index('.menghuo = {'); blk=p[i:p.index('\n        },',i)]
hooks=[(int(x,16),nm) for nm,vals in re.findall(r'\.(\w+)\s*=\s*(\{[^}]*\}|0x[0-9A-F]+u)',blk) for x in re.findall(r'0x([0-9A-F]+)u',vals)]
# our own addresses
ours={}
for f in glob.glob(src+'/**/*.cpp',recursive=True)+glob.glob(src+'/**/*.h',recursive=True):
    for ln,l in enumerate(open(f,encoding='utf-8',errors='replace'),1):
        c=l.split('//')[0]
        for x in re.findall(r'0x0*([4-7][0-9A-Fa-f]{5})\b',c): ours.setdefault(int(x,16),[]).append(f"{f.replace(chr(92),'/').split('/')[-1]}:{ln}")
print('our addresses',len(ours))
for g,v,k,nm in [(s[0][8:],s[1],s[3],s[6]) for s in sites]+[('hook',v,14 if v<0x6f0000 else 1,nm) for v,nm in hooks]:
    near=[(hex(a),w) for a,w in ours.items() if v-8<=a<v+k]
    if near: print('NEAR',g,hex(v),nm,near)
# every compare with 0x29 / 0x28 in code that the tables do not cover
cov={s[1]+s[4] for s in sites}
hk=[v for v,_ in hooks]
text=secs[0]; blob=d[text[2]:text[2]+text[3]]
left=[]
for m in re.finditer(rb'(?:\x83[\xf8-\xff]|\x83[\x78-\x7f].|\x80[\xf8-\xff]|\x3c)([\x28\x29])',blob,re.S):
    v=text[0]+m.end()-1
    if v in cov or any(h<=v<h+36 for h in hk): continue
    left.append((v,m[1][0],m.start()))
print('uncovered 28/29 compares',len(left))
print(' '.join(f'{v:X}:{b:X}' for v,b,_ in left))
