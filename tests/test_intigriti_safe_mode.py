import json, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from app import bugbounty

def test_exact_scope_headers_paths(tmp_path, monkeypatch):
    monkeypatch.setattr(bugbounty, "STORE", tmp_path/"bb.json")
    scope=json.dumps({"allowed":["www.example.nl"],"excluded":[],"rate_limit_rps":2,
      "exact_hosts":True,"safe_mode":True,
      "custom_headers":{"X-Intigriti-Username":"vanshkhandekar"},
      "excluded_paths":["/checkout","/payment","/cms"],
      "user_agent":"ITACHI intigriti"})
    p=bugbounty.save_program("ICI",scope,True)
    assert bugbounty.in_scope(p,"https://www.example.nl/account")
    assert not bugbounty.in_scope(p,"https://api.example.nl/account")
    assert not bugbounty.in_scope(p,"https://www.example.nl/checkout")
    assert p["custom_headers"]["X-Intigriti-Username"]=="vanshkhandekar"

class H(BaseHTTPRequestHandler):
    seen=[]
    def log_message(self,*a): pass
    def do_GET(self):
        H.seen.append((time.time(),self.path,self.headers.get("X-Intigriti-Username"),self.headers.get("User-Agent")))
        body=b"<html>account</html>"
        self.send_response(200); self.send_header("Content-Type","text/html")
        self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body)

def test_header_every_request_and_global_rate(tmp_path, monkeypatch):
    monkeypatch.setattr(bugbounty, "STORE", tmp_path/"bb.json")
    H.seen=[]
    srv=ThreadingHTTPServer(("127.0.0.1",0),H); threading.Thread(target=srv.serve_forever,daemon=True).start()
    base=f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        scope=json.dumps({"allowed":["127.0.0.1"],"rate_limit_rps":2,"exact_hosts":True,"safe_mode":True,
          "custom_headers":{"X-Intigriti-Username":"vanshkhandekar"},"user_agent":"ITACHI intigriti"})
        p=bugbounty.save_program("Lab",scope,True)
        lim=bugbounty._RateLimiter(2)
        clients=[bugbounty._Client(p,{"cookies":{},"headers":{}},2,lim) for _ in range(3)]
        for c in clients: assert c.get(base+"/").status_code==200
        assert all(x[2]=="vanshkhandekar" and "intigriti" in x[3] for x in H.seen)
        gaps=[H.seen[i+1][0]-H.seen[i][0] for i in range(len(H.seen)-1)]
        assert all(g>=0.45 for g in gaps), gaps
    finally: srv.shutdown()
