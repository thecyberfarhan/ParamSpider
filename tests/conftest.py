import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest


class _Handler(BaseHTTPRequestHandler):
    """A tiny CDX-API-shaped target: /cdx replies with a couple of archived
    URLs, /hang never responds (within the test's short timeout), /fail
    always 500s."""
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path.startswith('/cdx'):
            self.send_response(200)
            self.send_header('Content-Type', 'text/plain')
            self.end_headers()
            self.wfile.write(
                b'https://example.com/a?id=1&token=\n'
                b'https://example.com/b.png?x=1\n'
            )
        elif self.path.startswith('/hang'):
            # blocks forever rather than time.sleep()-ing: a test patches
            # paramspider.client's `time.sleep` to skip the real retry
            # backoff, and since `client` does a plain `import time`, that
            # patch acts on the one shared `time` module process-wide --
            # including this handler, if it used time.sleep too
            threading.Event().wait()
        elif self.path.startswith('/fail'):
            self.send_response(500)
            self.end_headers()
        else:
            self.send_response(404)
            self.end_headers()


@pytest.fixture(scope='session')
def server():
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), _Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield 'http://127.0.0.1:%d' % httpd.server_address[1]
    httpd.shutdown()
