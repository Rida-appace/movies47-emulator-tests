"""Loopback-only deterministic synthetic poster endpoint; never proxies user media."""
from http.server import BaseHTTPRequestHandler,HTTPServer
import struct,zlib,hashlib
images={}
def image(n):
    def chunk(k,b):return struct.pack('>I',len(b))+k+b+struct.pack('>I',zlib.crc32(k+b)&0xffffffff)
    # Same bounded image dimensions and bytes for every release.
    body=b''.join(b'\0'+b''.join(hashlib.sha256((str(n)+':'+str(y)+':'+str(x)).encode()).digest()[:3] for x in range(120)) for y in range(180))
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',120,180,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(body,6))+chunk(b'IEND',b'')
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:n=int(self.path.rsplit('/',1)[1].split('.')[0])%256
        except ValueError:self.send_error(404);return
        if n not in images:images[n]=image(n)
        data=images[n];self.send_response(200);self.send_header('Content-Type','image/png');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
    def log_message(self,*args):pass
# Precompute once during emulator boot; later versions get identical server latency.
for n in range(256):images[n]=image(n)
HTTPServer(('127.0.0.1',8787),Handler).serve_forever()
