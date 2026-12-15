from __future__ import annotations

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
import webbrowser


def serve_and_open_3d(trace_path: Path, web_dir: Path) -> str:
    """Serve only the viewer and selected trace on loopback until interrupted."""
    trace_path = trace_path.resolve(strict=True)
    web_dir = web_dir.resolve(strict=True)
    if not trace_path.is_file():
        raise ValueError("o rastro precisa ser um arquivo JSON existente")
    if trace_path.suffix.lower() != ".json":
        raise ValueError("o rastro visual precisa ter extensão .json")
    if not (web_dir / "index.html").is_file():
        raise ValueError("index.html do visualizador não foi encontrado")

    class ViewerHandler(SimpleHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path.split("?", 1)[0] == f"/traces/{trace_path.name}":
                try:
                    payload = trace_path.read_bytes()
                except OSError:
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(payload)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(payload)
                return
            if self.path.split("?", 1)[0].startswith("/traces/"):
                self.send_error(404)
                return
            if self.path == "/":
                self.path = "/index.html"
            super().do_GET()

        def log_message(self, format: str, *args: object) -> None:
            print("[visualizador] " + format % args)

    handler = partial(ViewerHandler, directory=str(web_dir))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    server.daemon_threads = True
    port = server.server_address[1]
    url = f"http://127.0.0.1:{port}/?trace=/traces/{trace_path.name}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"Visualizador 3D: {url}")
    print("Servidor local restrito a 127.0.0.1. Pressione Ctrl+C para encerrar.")
    webbrowser.open(url)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        server.server_close()
    return url


def write_visualization_trace(trace: dict[str, object], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(trace, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
