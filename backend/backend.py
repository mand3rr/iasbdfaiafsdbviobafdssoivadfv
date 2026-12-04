import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

try:
    from pysteamauth import Steam
    from pysteamauth.base import BaseCookieStorage, BaseRequestStrategy
except ImportError as e:
    print('IMPORT ERROR:', e)
    print('backend will still run for testing')
    Steam = None

from pysteamauth.base import BaseCookieStorage, BaseRequestStrategy

# login -> {'steam': Steam, 'event': asyncio.Event, 'result': None, 'error': None, 'needs_mobile': False}
pending = {}

class Handler(BaseHTTPRequestHandler):
    def _cors(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'POST, OPTIONS, GET')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')

    def do_OPTIONS(self):
        self.send_response(200)
        self._cors()
        self.end_headers()

    def do_GET(self):
        if self.path.startswith('/status/'):
            login = self.path.split('/status/', 1)[1]
            self.handle_status(login)
        elif self.path == '/completed':
            self.handle_completed()
        else:
            self.send_response(200)
            self._cors()
            self.send_header('Content-Type', 'text/plain')
            self.end_headers()
            self.wfile.write(b'ok')

    def do_POST(self):
        length = int(self.headers.get('Content-Length', 0))
        data = json.loads(self.rfile.read(length).decode() or '{}')
        if self.path == '/login':
            self.handle_login(data)
        else:
            self.reply(404, {'error': 'not found'})

    def handle_login(self, data):
        login = data.get('login', '').strip()
        password = data.get('password', '')
        if not login or not password:
            self.reply(400, {'error': 'login and password required'})
            return

        # Always start a fresh login, clear any old pending for this user
        if login in pending:
            print(f"[login] clearing old pending for {login}")
            pending.pop(login, None)

        def run():
            try:
                asyncio.run(self.do_login(login, password))
            except Exception as e:
                print(f"[login] thread error for {login}: {e}")
                pending[login] = {'error': str(e), 'done': True}

        pending[login] = {'done': False, 'needs_mobile': False}
        threading.Thread(target=run, daemon=True).start()
        self.reply(200, {'status': 'pending', 'login': login})

    def handle_status(self, login):
        info = pending.get(login)
        if not info:
            self.reply(404, {'error': 'no session'})
            return
        if info.get('error'):
            self.reply(200, {'status': 'error', 'error': info['error']})
            return
        if info.get('done'):
            self.reply(200, {'status': 'ok', **info.get('result', {})})
            return
        if info.get('needs_mobile'):
            self.reply(200, {'status': 'needs_mobile', 'login': login})
            return
        self.reply(200, {'status': 'pending'})

    async def do_login(self, login, password):
        print(f"[login] do_login entered for {login}")
        print(f"[login] start {login}")
        async def twofactor_callback(auth_session, background_poll=None):
            # signal frontend that mobile confirmation is needed
            print(f"[login] needs mobile for {login}")
            pending[login]['needs_mobile'] = True
            # Return None so steam.py continues polling for phone approval.
            # Do NOT return the poll result — it is a protobuf object, not a code string.
            return None

        steam = Steam(
            login=login,
            password=password,
            cookie_storage=BaseCookieStorage(),
            request_strategy=BaseRequestStrategy(),
            twofactor_callback=twofactor_callback,
        )
        pending[login]['steam'] = steam
        try:
            print(f"[login] calling login_to_steam for {login}")
            await steam.login_to_steam()
            print(f"[login] login_to_steam done for {login}, steamid={getattr(steam, '_steamid', None)}")
            cookies = {}
            try:
                cookies = dict(await steam.cookies())
            except Exception:
                pass
            pending[login] = {
                'done': True,
                'result': {
                    'success': True,
                    'steamid': str(steam.steamid) if getattr(steam, '_steamid', None) else None,
                    'login': steam.login,
                    'cookies': cookies,
                }
            }
        except Exception as e:
            pending[login] = {'done': True, 'error': str(e)}

    def handle_completed(self):
        done = []
        for login, info in list(pending.items()):
            if info.get('done') and info.get('result'):
                done.append({'login': login, **info['result']})
        self.reply(200, {'accounts': done})

    def reply(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self._cors()
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        print(f"[backend] {self.address_string()} - {format % args}")

if __name__ == '__main__':
    print('backend on http://localhost:8082')
    HTTPServer(('127.0.0.1', 8082), Handler).serve_forever()
