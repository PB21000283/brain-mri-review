"""Local preview only: bind loopback; no open public server by default."""
import argparse
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from functools import partial

p = argparse.ArgumentParser()
p.add_argument('--port', type=int, default=4173)
p.add_argument('--directory', default='dist')
a = p.parse_args()
print(f'Local preview: http://127.0.0.1:{a.port}', flush=True)
ThreadingHTTPServer(('127.0.0.1', a.port), partial(SimpleHTTPRequestHandler, directory=a.directory)).serve_forever()
