"""Stands in for the live page and for the place the single installer downloads from: what belongs to OCR Plus comes from the new build, everything else from the real hosts. Needs port 443."""
import http.server, os, socket, ssl, subprocess, sys, threading, time
SITE, LOG = "site", open("out/served.txt", "a", buffering=1)
PAGE, RAW = "ryanhebert0511.github.io", "raw.githubusercontent.com"
IPS = {PAGE: "185.199.108.153", RAW: "185.199.108.133"}
TYPES = {".html": "text/html", ".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css", ".woff2": "font/woff2", ".wasm": "application/wasm", ".json": "application/json", ".webmanifest": "application/manifest+json", ".png": "image/png", ".txt": "text/plain", ".py": "text/plain", ".sh": "application/x-sh", ".zip": "application/zip", ".gz": "application/gzip"}


class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        path, code, body = self.path.split("?")[0], 200, b""
        host = RAW if (self.headers.get("host") or "").split(":")[0] == RAW else PAGE
        if host == RAW and path.startswith("/ryanhebert0511/h/main/ocr/") and os.path.isfile(SITE + path[len("/ryanhebert0511/h/main/ocr"):]):
            path = path.replace("/ryanhebert0511/h/main/ocr/", "/h/ocr/")
        if path.startswith("/h/ocr/"):
            p = SITE + path[len("/h/ocr"):] + ("index.html" if path.endswith("/") else "")
            if os.path.isfile(p) and ".." not in p:
                body = open(p, "rb").read()
            else:
                code = 404
            kind, here = TYPES.get(os.path.splitext(p)[1], "application/octet-stream"), "new"
        else:
            r = subprocess.run(["curl", "-sS", "--max-time", "60", "--resolve", "%s:443:%s" % (host, IPS[host]), "-w", "%{stderr}%{http_code} %{content_type}", "https://%s%s" % (host, self.path)], capture_output=True)
            tail = (r.stderr.decode("utf-8", "replace").split() or ["502"])
            code, kind, body, here = int(tail[0]) if tail[0].isdigit() and tail[0] != "000" else 502, " ".join(tail[1:]) or "application/octet-stream", r.stdout, "live"
        LOG.write("%s %s %s %s %d %s\n" % (time.strftime("%H:%M:%S"), here, code, ("raw " if host == RAW else "") + self.path, len(body), self.headers.get("user-agent", "")[:60]))
        self.send_response(code)
        self.send_header("content-type", kind)
        self.send_header("content-length", str(len(body)))
        self.send_header("cache-control", "max-age=600")
        self.end_headers()
        try:
            self.wfile.write(body)
        except OSError:
            pass

    def log_message(self, *a):
        pass


class Six(http.server.ThreadingHTTPServer):
    address_family = socket.AF_INET6


c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
c.load_cert_chain("leaf.pem", "leaf.key")
for S, at in ((http.server.ThreadingHTTPServer, "127.0.0.1"), (Six, "::1")):
    try:
        s = S((at, int(os.environ.get("PORT", "443"))), H)
    except OSError as e:
        print("no server on", at, e, flush=True)
        continue
    s.daemon_threads = True
    s.socket = c.wrap_socket(s.socket, server_side=True, do_handshake_on_connect=False)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    print("serving on", at, flush=True)
while True:
    time.sleep(3600)
