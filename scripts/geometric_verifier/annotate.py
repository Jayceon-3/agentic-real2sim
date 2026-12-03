"""Serve the manual polygon annotator on loopback; no external services."""

import argparse
import io
import json
import re
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from mask_utils import EXPECTED_FRAMES, read_mask
from prepare_views import DEFAULT_OUTPUT

ASSETS = Path(__file__).resolve().parent


def make_handler(root, token):
    root = Path(root).resolve()

    class Handler(BaseHTTPRequestHandler):
        def reply(self, code, content, kind="application/json"):
            if isinstance(content, (dict, list)):
                content = json.dumps(content).encode()
            elif isinstance(content, str):
                content = content.encode()
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' blob: data:; style-src 'self'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(content)

        def host_allowed(self):
            port = self.server.server_port
            return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

        def do_GET(self):
            if not self.host_allowed():
                return self.reply(403, {"error": "Use the printed localhost URL"})
            path = urlsplit(self.path).path
            if path == "/api/session":
                manifest = json.loads((root / "views.json").read_text())
                views = []
                for view in manifest["views"]:
                    frame = view["source_frame"]
                    saved = root / "source_masks" / f"{frame:06d}.png"
                    row = {"frame": frame, "image": "/" + view["image"],
                           "image_sha256": view["image_sha256"], "saved_mask": None}
                    if saved.exists():
                        try:
                            _, count = read_mask(saved)
                            row.update(saved_mask=f"/source_masks/{frame:06d}.png", foreground_pixels=count)
                        except (OSError, ValueError) as exc:
                            row["mask_error"] = str(exc)
                    views.append(row)
                return self.reply(200, {"token": token, "object_id": manifest["object_id"],
                                        "image_size_wh": manifest["image_size_wh"],
                                        "output_directory": str(root / "source_masks"), "views": views})
            assets = {"/": ("annotation.html", "text/html; charset=utf-8"),
                      "/app.js": ("app.js", "text/javascript; charset=utf-8"),
                      "/style.css": ("style.css", "text/css; charset=utf-8")}
            if path in assets:
                name, kind = assets[path]
                return self.reply(200, (ASSETS / name).read_bytes(), kind)
            match = re.fullmatch(r"/(source_frames|source_masks)/(000000|000193)\.png", path)
            if match:
                file = root / match[1] / (match[2] + ".png")
                if file.is_file():
                    return self.reply(200, file.read_bytes(), "image/png")
            return self.reply(404, {"error": "Not found"})

        def do_POST(self):
            port = self.server.server_port
            origin = self.headers.get("Origin")
            if (not self.host_allowed() or self.headers.get("X-Annotation-Token") != token
                    or origin not in (None, f"http://127.0.0.1:{port}", f"http://localhost:{port}")):
                return self.reply(403, {"error": "Invalid local annotation session"})
            match = re.fullmatch(r"/api/masks/(000000|000193)", urlsplit(self.path).path)
            if not match:
                return self.reply(404, {"error": "Unknown source frame"})
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 2_000_000:
                    raise ValueError("Expected a PNG smaller than 2 MB")
                mask, count = read_mask(io.BytesIO(self.rfile.read(length)))
                directory = root / "source_masks"
                directory.mkdir(parents=True, exist_ok=True)
                target = directory / f"{match[1]}.png"
                temporary = directory / f".{match[1]}.{secrets.token_hex(8)}.tmp"
                try:
                    mask.save(temporary, format="PNG")
                    temporary.replace(target)
                finally:
                    temporary.unlink(missing_ok=True)
                return self.reply(200, {"path": str(target), "foreground_pixels": count,
                                        "download": f"/source_masks/{match[1]}.png"})
            except (ValueError, OSError) as exc:
                return self.reply(400, {"error": str(exc)})

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    try:
        manifest = json.loads((args.root / "views.json").read_text())
        if (manifest["image_size_wh"] != [574, 434]
                or sorted(v["source_frame"] for v in manifest["views"]) != list(EXPECTED_FRAMES)):
            raise ValueError("Expected prepared frames 0 and 193 at 574 x 434")
        for frame in EXPECTED_FRAMES:
            if not (args.root / "source_frames" / f"{frame:06d}.png").is_file():
                raise ValueError(f"Missing source frame {frame}; run prepare_views.py")
        server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(args.root, secrets.token_urlsafe(32)))
    except (KeyError, ValueError, OSError) as exc:
        parser.exit(1, f"Cannot start annotation server: {exc}\n")
    print(f"Open http://127.0.0.1:{server.server_port}", flush=True)
    print(f"Manual masks save to: {args.root.resolve() / 'source_masks'}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
