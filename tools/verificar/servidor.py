#!/usr/bin/env python3
"""Sirve el repo en 127.0.0.1 para `tools/verificar.sh completo`, con la misma cabecera que GitHub Pages
(`Access-Control-Allow-Origin: *`). Sin ella, el HTML sin internet no puede grabar los datos de la página local
(los pide desde un archivo `file://`) y la revisión se queda esperando.

Uso: servidor.py <puerto>      (sirve la carpeta desde la que se llama; no guarda caché)
"""
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer


class Como_Pages(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *args):   # silencio: la evidencia va en resumen.md
        pass


if __name__ == "__main__":
    if len(sys.argv) != 2 or not sys.argv[1].isdigit():
        sys.exit(__doc__)
    ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), Como_Pages).serve_forever()
