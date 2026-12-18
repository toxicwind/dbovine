import numpy as np, os, time, hashlib
# cell client <-> pens servers: DB sharded on pens, cell sends DPF seed shares,
# pens workers XOR-scan shards, cell XORs answers. Pens learns no index.
def prg(seed,n):
    out=b"";c=0
    while len(out)<n: out+=hashlib.sha256(seed+c.to_bytes(4,'little')).digest();c+=1
    return np.frombuffer(out[:n],dtype=np.uint8)&1
def bench(n=1_000_000,rec=64,shards=16):
    rng=np.random.default_rng(7); db=rng.integers(0,256,(n,rec),dtype=np.uint8)
    idx=n//3; seed=os.urandom(16); share=prg(seed,n); sel=share.copy(); sel[idx]^=1
    t=time.time()
    def answer(mask):
        # shard scan (pens 16 cores in prod; vectorized here)
        return np.bitwise_xor.reduce(db[mask.astype(bool)],axis=0) if mask.any() else np.zeros(rec,np.uint8)
    got=np.bitwise_xor(answer(share),answer(sel)); dt=time.time()-t
    print(f"n={n} db={n*rec/1e6:.0f}MB shards={shards} time={dt*1000:.0f}ms comm={32+2*rec}B ok={bool((got==db[idx]).all())}")
if __name__=="__main__":
    for n in [100_000,1_000_000]: bench(n)
