import numpy as np,time,os,hashlib
# Matrix PIR: DB n x rec reshaped sqrt(n) x sqrt(n)*rec; query = selection row.
# Comm O(sqrt(n)) not O(n); scan is one matvec. Reverse-LSP/AST: rows = symbols,
# record = definition location; cell queries symbol privately from code index.
def bench(n=1_000_000,rec=64):
    s=int(n**0.5); db=np.random.default_rng(3).integers(0,256,(s,s*rec),dtype=np.uint8)
    idx=n//3; r,c=divmod(idx,s)
    # two-share query vector over GF(2) per byte-column block
    share=np.random.default_rng().integers(0,2,s,dtype=np.uint8); sel=share.copy(); sel[r]^=1
    t=time.time()
    def ans(mask):
        rows=db[mask.astype(bool)]
        return np.bitwise_xor.reduce(rows,axis=0) if len(rows) else np.zeros(s*rec,np.uint8)
    got=np.bitwise_xor(ans(share),ans(sel))[c*rec:(c+1)*rec]; dt=time.time()-t
    print(f"matrix n={n} time={dt*1000:.0f}ms comm={2*s+2*s*rec}B ok={bool((got==db[r,c*rec:(c+1)*rec]).all())}")
for n in [100_000,1_000_000,16_000_000]: bench(n)
