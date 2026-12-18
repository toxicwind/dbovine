#!/usr/bin/env python3
"""DBovine MCP stdio: tools race, bench_real. JSON-RPC newline."""
import sys,json,subprocess
for line in sys.stdin:
    try: req=json.loads(line)
    except: continue
    m=req.get("method"); i=req.get("id")
    if m=="initialize": res={"protocolVersion":"2024-11-05","capabilities":{"tools":{"listChanged":False}},"serverInfo":{"name":"dbovine","version":"0.1.0"}}
    elif m=="tools/list": res={"tools":[{"name":"race","description":"PIR route race","inputSchema":{"type":"object","properties":{}}},{"name":"bench_real","description":"real fleet TF-IDF+PIR bench","inputSchema":{"type":"object","properties":{}}}]}
    elif m=="tools/call":
        name=req["params"]["name"]; f="race.py" if name=="race" else "bench_real.py"
        out=subprocess.run([sys.executable,f],capture_output=True,text=True).stdout
        res={"content":[{"type":"text","text":out}]}
    elif m=="ping": res={}
    else: continue
    print(json.dumps({"jsonrpc":"2.0","id":i,"result":res}),flush=True)
