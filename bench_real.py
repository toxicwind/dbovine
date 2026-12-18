"""Real-data ML bench: TF-IDF over real #fleet messages, private retrieval of top hit.
No synthetic DB. Data = squawk fleet read (real pens messages)."""
import subprocess,re,time,hashlib,os
import numpy as np
import glob
files=sorted(glob.glob(os.path.expanduser("~/.squawk-bus/squawk-root/fleet/*.md")))[-2000:]
if files:
    docs=[open(f,errors="ignore").read() for f in files]
    raw=""
else:
    raw=subprocess.run([os.path.expanduser("~/workspace/bin/squawk"),"read","fleet","--n","2000"],capture_output=True,text=True).stdout
docs=docs if files else re.findall(r"^\[\d+\] .*?\n(.*?)(?=^\[\d+\] |\Z)",raw,re.M|re.S)
docs=[d.strip() for d in docs if len(d.strip())>20]
print(f"real docs={len(docs)} chars={sum(map(len,docs))}")
vocab={}
for d in docs:
    for w in re.findall(r"[a-z]{3,}",d.lower()): vocab[w]=vocab.get(w,0)+1
vocab={w:i for i,(w,c) in enumerate(sorted(vocab.items(),key=lambda x:-x[1])[:2000])}
X=np.zeros((len(docs),len(vocab)),dtype=np.float32)
for i,d in enumerate(docs):
    for w in re.findall(r"[a-z]{3,}",d.lower()):
        if w in vocab: X[i,vocab[w]]+=1
idf=np.log(len(docs)/(1+(X>0).sum(0))); X*=idf; X/= (np.linalg.norm(X,axis=1,keepdims=True)+1e-9)
q=np.zeros(len(vocab),dtype=np.float32)
for w in "spaces mirror bulletin triple".split():
    if w in vocab: q[vocab[w]]=idf[vocab[w]]
t=time.time(); scores=X@q; top=int(scores.argmax()); print(f"tfidf query {(time.time()-t)*1000:.1f}ms top={top} score={scores[top]:.3f}")
# private retrieval of top doc record (64B hash record) via DPF shares
rec=np.stack([np.frombuffer(hashlib.sha256(d.encode()).digest(),dtype=np.uint8) for d in docs])
seed=os.urandom(16)
def prg(s,n):
    out=b"";c=0
    while len(out)<n: out+=hashlib.sha256(s+c.to_bytes(4,'little')).digest();c+=1
    return np.frombuffer(out[:n],dtype=np.uint8)&1
share=prg(seed,len(docs)); sel=share.copy(); sel[top]^=1
t=time.time()
def ans(m): return np.bitwise_xor.reduce(rec[m.astype(bool)],axis=0)
got=np.bitwise_xor(ans(share),ans(sel)); print(f"pir retrieve {(time.time()-t)*1000:.1f}ms comm={32+64}B ok={bool((got==rec[top]).all())}")
print("top doc:",docs[top][:160].replace(chr(10),' '))
