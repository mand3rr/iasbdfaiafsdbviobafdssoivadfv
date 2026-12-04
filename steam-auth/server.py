import http.server
import socketserver
import urllib.request
import urllib.error
import os
import http.cookiejar
import time

PORT = 8081
STEAM_BASE = 'https://steamcommunity.com'

cookie_jar = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cookie_jar))

# simple last-request timestamp for light throttling
last_req = 0

class ReverseProxyHandler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.should_proxy():
            self.proxy()
        else:
            super().do_GET()

    def do_POST(self):
        if self.should_proxy():
            self.proxy()
        else:
            self.send_error(404)

    def should_proxy(self):
        p = self.path
        return (p.startswith('/login/') or p.startswith('/um/') or
                p.startswith('/.well-known/') or p.startswith('/actions/') or
                p.startswith('/login/home'))

    def proxy(self):
        global last_req
        # light throttle so we don't hammer Steam
        now = time.time()
        if now - last_req < 0.15:
            time.sleep(0.15 - (now - last_req))
        last_req = time.time()

        url = STEAM_BASE + self.path
        length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(length) if length else None

        req = urllib.request.Request(url, data=body, method=self.command)
        # pass through client headers that matter
        for k in ('User-Agent', 'Accept', 'Accept-Language', 'Accept-Encoding',
                  'Content-Type', 'Origin', 'Referer', 'Cookie', 'X-Requested-With'):
            v = self.headers.get(k)
            if v:
                req.add_header(k, v)
        # make it look like a real browser on steamcommunity
        req.add_header('User-Agent', self.headers.get('User-Agent',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'))
        if 'Origin' not in req.headers:
            req.add_header('Origin', STEAM_BASE)
        if 'Referer' not in req.headers:
            req.add_header('Referer', STEAM_BASE + '/login/home/')
        req.add_header('Sec-Fetch-Dest', 'empty')
        req.add_header('Sec-Fetch-Mode', 'cors')
        req.add_header('Sec-Fetch-Site', 'same-origin')

        try:
            with opener.open(req, timeout=45) as resp:
                self.send_response(resp.status)
                for k, v in resp.headers.items():
                    lk = k.lower()
                    if lk not in ('transfer-encoding', 'content-encoding', 'connection', 'content-length'):
                        self.send_header(k, v)
                self.send_header('Access-Control-Allow-Origin', '*')
                data = resp.read()
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)
        except urllib.error.HTTPError as e:
            self.send_response(e.code)
            for k, v in e.headers.items():
                if k.lower() not in ('transfer-encoding', 'content-encoding', 'connection'):
                    self.send_header(k, v)
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            self.wfile.write(e.read())
        except Exception as e:
            self.send_error(502, str(e))

    def log_message(self, format, *args):
        print(f"[steam-auth] {self.address_string()} - {format % args}")

if __name__ == '__main__':
    os.chdir(os.path.dirname(__file__) or '.')
    print(f'Steam form reverse proxy on http://localhost:{PORT}')
    with socketserver.TCPServer(('', PORT), ReverseProxyHandler) as httpd:
        httpd.serve_forever()
