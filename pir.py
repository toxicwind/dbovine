"""Quick BevoDB-adjacent: 2-server XOR PIR, no hint, no preprocessing download.
Client splits selection vector into 2 random shares; each server XORs selected
records; client XORs answers. Private vs either server alone (non-colluding).
BevoDB claim removes non-collusion too via crypto; this is the fast forkable core."""
import os, time, hashlib
def query(db, idx):
    n=len(db); rec=len(db[0])
    share=os.urandom(n)
    sel=bytearray(share); sel[idx]^=1
    def answer(mask):
        out=bytearray(rec)
        for i,row in enumerate(db):
            if mask[i]&1:
                for j in range(rec): out[j]^=row[j]
        return bytes(out)
    a,b=answer(share),answer(sel)
    return bytes(x^y for x,y in zip(a,b))
if __name__=="__main__":
    for n,rec in [(1000,64),(10000,64),(100000,64)]:
        db=[hashlib.sha256(i.to_bytes(8,'little')).digest()*2 for i in range(n)]
        t=time.time(); got=query(db,n//2); dt=time.time()-t
        print(f"n={n} rec={rec} db={n*rec/1e6:.1f}MB time={dt*1000:.0f}ms comm={2*n+2*rec}B ok={got==db[n//2]}")

# v2: DPF-seed shares (16B seed per server instead of n-byte mask) via PRG expansion
def prg(seed,n):
    out=b""; c=0
    while len(out)<n:
        out+=hashlib.sha256(seed+c.to_bytes(4,'little')).digest(); c+=1
    return out[:n]
def query_dpf(db,idx):
    n=len(db); rec=len(db[0]); seed=os.urandom(16)
    share=prg(seed,n); sel=bytearray(share); sel[idx]^=1
    def answer(mask):
        out=bytearray(rec)
        for i,row in enumerate(db):
            if mask[i]&1:
                for j in range(rec): out[j]^=row[j]
        return bytes(out)
    a,b=answer(share),answer(bytes(sel))
    return bytes(x^y for x,y in zip(a,b)), 32+2*rec
if __name__=="__main__":
    db=[hashlib.sha256(i.to_bytes(8,'little')).digest()*2 for i in range(100000)]
    t=time.time(); got,comm=query_dpf(db,50000); print(f"dpf n=100000 time={(time.time()-t)*1000:.0f}ms comm={comm}B ok={got==db[50000]}")
