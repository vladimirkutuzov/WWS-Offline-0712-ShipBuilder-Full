# -*- coding: utf-8 -*-
"""Local HTTP server + UI host for WWS-Offline-0712 ShipBuilder (Python 2.7)."""
from __future__ import print_function
import BaseHTTPServer
import codecs
import json
import os
import SocketServer
import sys
import threading
import traceback
import webbrowser

# Python 2.7 does not know Windows cp65001; alias it to utf-8 to prevent LookupError.
codecs.register(lambda name: codecs.lookup('utf-8') if name.lower() == 'cp65001' else None)

HERE = os.path.dirname(os.path.abspath(
    __file__.decode('mbcs' if os.name == 'nt' else 'utf-8')
    if isinstance(__file__, bytes) else __file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import catalog
import builder

HOST = '127.0.0.1'
PORT = 20718
INDEX_HTML = os.path.join(HERE, 'index.html')
LOCK = threading.Lock()


class ThreadedHTTP(SocketServer.ThreadingMixIn, BaseHTTPServer.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class Handler(BaseHTTPServer.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        sys.stdout.write('[ShipBuilder] ' + (fmt % args) + '\n')
        sys.stdout.flush()

    def _send(self, code, body, ctype='application/json; charset=utf-8'):
        if isinstance(body, unicode):
            body = body.encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, code, obj):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode('utf-8'))

    def _read_json(self):
        length = int(self.headers.get('Content-Length') or 0)
        raw = self.rfile.read(length) if length > 0 else '{}'
        return json.loads(raw.decode('utf-8'))

    def do_GET(self):
        path = self.path.split('?', 1)[0]
        try:
            if path in ('/', '/index.html'):
                with open(INDEX_HTML, 'rb') as f:
                    self._send(200, f.read(), 'text/html; charset=utf-8')
                return
            if path == '/api/status':
                running = builder.running_game_processes()
                self._send_json(200, {
                    'ok': True,
                    'running': running,
                    'fullDumpExists': os.path.isfile(catalog.STOCK_DUMP_PATH),
                    'gameRoot': catalog.ROOT,
                })
                return
            if path == '/api/catalog':
                cat = catalog.load_catalog()
                self._send_json(200, cat)
                return
            if path == '/api/ships':
                self._send_json(200, {'ships': builder.list_custom_ships()})
                return
            if path == '/api/containers':
                self._send_json(200, builder.get_container_state())
                return
            self._send_json(404, {'ok': False, 'error': 'Not found'})
        except Exception as exc:
            traceback.print_exc()
            self._send_json(500, {'ok': False, 'error': unicode(exc)})

    def do_POST(self):
        path = self.path.split('?', 1)[0]
        try:
            payload = self._read_json()
            if path == '/api/install':
                with LOCK:
                    res = builder.install_custom_ship(payload)
                self._send_json(200, res)
                return
            if path == '/api/delete':
                ship_id = payload.get('shipId')
                if not ship_id:
                    self._send_json(400, {'ok': False, 'error': 'Missing shipId'})
                    return
                with LOCK:
                    res = builder.delete_custom_ship(ship_id)
                self._send_json(200, res)
                return
            if path == '/api/request-redump':
                flag = catalog.STOCK_DUMP_PATH + '.refresh'
                with open(flag, 'wb') as f:
                    f.write('1\n')
                self._send_json(200, {'ok': True, 'message': 'Catalog will re-extract on next game launch.'})
                return
            if path == '/api/containers/rates':
                with LOCK:
                    res = builder.save_container_rates(payload)
                self._send_json(200, res)
                return
            if path == '/api/containers/add':
                with LOCK:
                    res = builder.add_containers_to_account(payload)
                self._send_json(200, res)
                return
            if path == '/api/containers/remove':
                with LOCK:
                    res = builder.remove_containers_from_account(payload)
                self._send_json(200, res)
                return
            self._send_json(404, {'ok': False, 'error': 'Not found'})
        except Exception as exc:
            traceback.print_exc()
            self._send_json(400, {'ok': False, 'error': unicode(exc)})


def main():
    no_browser = '--no-browser' in sys.argv
    port = PORT
    for arg in sys.argv[1:]:
        if arg.startswith('--port='):
            port = int(arg.split('=', 1)[1])
    server = ThreadedHTTP((HOST, port), Handler)
    url = 'http://%s:%d/' % (HOST, port)
    print('============================================================')
    print('  WWS-Offline-0712 ShipBuilder UI')
    print('  URL: ' + url)
    root_text = catalog.ROOT.encode('utf-8', 'replace') if isinstance(catalog.ROOT, unicode) else str(catalog.ROOT)
    print('  Game Root: ' + root_text)
    print('  Close this window (or press Ctrl+C) to stop ShipBuilder.')
    print('============================================================')
    sys.stdout.flush()
    if not no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
