"""Isolated checks; synthetic fixtures never become actual source annotations."""

import contextlib
import io
import json
import os
import shutil
from pathlib import Path
import subprocess
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import numpy as np
from PIL import Image

from annotate import make_handler
from mask_utils import read_mask
from prepare_views import prepare
from validate_masks import validate_directory


class Fixture(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix=".test-", dir=Path(__file__).parent)
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def png(self, pixels=None, **kwargs):
        if pixels is None:
            pixels = np.zeros((434, 574), dtype=np.uint8)
            pixels[10:20, 10:20] = 255
        out = io.BytesIO()
        Image.fromarray(pixels).save(out, format=kwargs.get("format", "PNG"))
        return out.getvalue()

    def prepare_fixture(self):
        inputs, cameras = self.root / "inputs.npz", self.root / "cameras.json"
        rgb = np.empty((2, 434, 574, 3), dtype=np.uint8)
        rgb[0] = [31, 73, 123]
        rgb[1] = [201, 111, 41]
        np.savez(inputs, rgb=rgb, frame_indices=np.array([193, 0]),
                 timestamps_seconds=np.array([193 / 30, 0.0]))
        cameras.write_text(json.dumps({"processed_size_wh": [574, 434], "frames": [
            {"source_frame": f, "timestamp_seconds": f / 30} for f in [0, 193]
        ]}))
        self.output = self.root / "output"
        with contextlib.redirect_stdout(io.StringIO()):
            manifest = prepare(inputs, cameras, self.output)
        return inputs, cameras, rgb, manifest

    def start_server(self):
        self.prepare_fixture()
        handler = make_handler(self.output, "test-token")
        handler.log_message = lambda *args: None
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()

        def stop():
            server.shutdown()
            server.server_close()
            worker.join()

        self.addCleanup(stop)
        self.url = f"http://127.0.0.1:{server.server_port}"


class ExtractionTests(Fixture):
    def test_frame_ids_not_array_positions_and_repeatability(self):
        inputs, cameras, rgb, manifest = self.prepare_fixture()
        self.assertEqual([v["array_slot"] for v in manifest["views"]], [1, 0])
        for frame, slot in [(0, 1), (193, 0)]:
            with Image.open(self.output / "source_frames" / f"{frame:06d}.png") as image:
                np.testing.assert_array_equal(np.asarray(image), rgb[slot])
        path = self.output / "source_frames/000000.png"
        before = path.stat().st_mtime_ns
        with contextlib.redirect_stdout(io.StringIO()):
            prepare(inputs, cameras, self.output)
        self.assertEqual(path.stat().st_mtime_ns, before)
        Image.new("RGB", (574, 434)).save(path)
        with self.assertRaisesRegex(ValueError, "Refusing to replace"):
            prepare(inputs, cameras, self.output)

    def test_missing_frame_and_timestamp_mismatch_fail_before_writing(self):
        inputs, cameras, _, _ = self.prepare_fixture()
        with self.assertRaisesRegex(ValueError, "exactly one"):
            prepare(inputs, cameras, self.root / "missing", frames=(1,))
        self.assertFalse((self.root / "missing").exists())
        data = json.loads(cameras.read_text())
        data["frames"][0]["timestamp_seconds"] = 10
        cameras.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "timestamp mismatch"):
            prepare(inputs, cameras, self.root / "mismatch")
        self.assertFalse((self.root / "mismatch").exists())


class MaskTests(Fixture):
    def test_valid_mask_and_directory(self):
        image, count = read_mask(io.BytesIO(self.png()))
        self.assertEqual(image.mode, "L")
        self.assertEqual(count, 100)
        for frame in [0, 193]:
            (self.root / f"{frame:06d}.png").write_bytes(self.png())
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(validate_directory(self.root))
        (self.root / "000193.png").unlink()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertFalse(validate_directory(self.root))

    def test_invalid_masks(self):
        rgba = np.zeros((434, 574, 4), dtype=np.uint8)
        rgb = np.zeros((434, 574, 3), dtype=np.uint8)
        rgb[0, 0] = [255, 0, 0]
        examples = [
            (self.png(np.zeros((10, 10), dtype=np.uint8)), "574 x 434"),
            (self.png(np.full((434, 574), 128, dtype=np.uint8)), "not binary"),
            (self.png(np.zeros((434, 574), dtype=np.uint8)), "empty"),
            (self.png(rgba), "opaque"),
            (self.png(rgb), "grayscale"),
            (self.png(format="BMP"), "PNG"),
        ]
        for content, message in examples:
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                read_mask(io.BytesIO(content))


class ServerTests(Fixture):
    def test_session_save_and_rejections(self):
        self.start_server()
        with urlopen(self.url + "/api/session") as response:
            session = json.load(response)
        self.assertEqual([v["frame"] for v in session["views"]], [0, 193])
        self.assertIsNone(session["views"][0]["saved_mask"])

        def post(path, content, token="test-token"):
            return urlopen(Request(self.url + path, data=content, method="POST", headers={
                "X-Annotation-Token": token, "Content-Type": "image/png"}))

        with post("/api/masks/000000", self.png()) as response:
            self.assertEqual(json.load(response)["foreground_pixels"], 100)
        with Image.open(self.output / "source_masks/000000.png") as image:
            self.assertEqual(image.mode, "L")
            self.assertEqual(image.size, (574, 434))
        for path, content, token, code in [
            ("/api/masks/000193", self.png(), "bad-token", 403),
            ("/api/masks/999999", self.png(), "test-token", 404),
            ("/api/masks/000193", self.png(np.zeros((434, 574), dtype=np.uint8)), "test-token", 400),
        ]:
            with self.subTest(path=path, code=code), self.assertRaises(HTTPError) as exc:
                post(path, content, token)
            self.assertEqual(exc.exception.code, code)
            exc.exception.close()
        self.assertFalse((self.output / "source_masks/000193.png").exists())


@unittest.skipUnless(os.environ.get("GEOMETRIC_VERIFIER_BROWSER_TEST") == "1", "Optional Chrome integration")
class BrowserTests(Fixture):
    def test_polygon_edit_zoom_export_and_restore(self):
        import websocket

        self.start_server()
        profile = self.root / "chrome-profile"
        chrome = (os.environ.get("GEOMETRIC_VERIFIER_CHROME") or shutil.which("google-chrome")
                  or shutil.which("chromium") or shutil.which("chromium-browser"))
        if not chrome and Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome").is_file():
            chrome = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
        if not chrome:
            self.skipTest("Optional browser integration requires Chrome or GEOMETRIC_VERIFIER_CHROME")
        process = subprocess.Popen([
            chrome, "--headless=new", "--remote-debugging-port=0", f"--user-data-dir={profile}",
            "--no-first-run", "--no-default-browser-check", "--disable-background-networking",
            "--disable-component-update", "--disable-sync", "--disable-extensions",
            "--disable-crash-reporter", "--disable-breakpad", "--use-mock-keychain", "about:blank"
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        def stop_chrome():
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)

        self.addCleanup(stop_chrome)
        deadline = time.monotonic() + 25
        while not (profile / "DevToolsActivePort").exists():
            if process.poll() is not None or time.monotonic() > deadline:
                self.fail("Chrome did not start its local debugging endpoint")
            time.sleep(0.05)
        port = (profile / "DevToolsActivePort").read_text().splitlines()[0]
        with urlopen(f"http://127.0.0.1:{port}/json/list") as response:
            target = next(t for t in json.load(response) if t["type"] == "page")
        connection = websocket.create_connection(target["webSocketDebuggerUrl"], suppress_origin=True, timeout=15)
        self.addCleanup(connection.close)
        request_id = 0

        def cdp(method, params):
            nonlocal request_id
            request_id += 1
            connection.send(json.dumps({"id": request_id, "method": method, "params": params}))
            while True:
                result = json.loads(connection.recv())
                if result.get("id") == request_id:
                    self.assertNotIn("error", result)
                    return result["result"]

        def evaluate(expression):
            result = cdp("Runtime.evaluate", {"expression": expression, "returnByValue": True, "awaitPromise": True})
            self.assertNotIn("exceptionDetails", result, result)
            return result["result"].get("value")

        def ready():
            deadline = time.monotonic() + 10
            while evaluate("document.body?.dataset.ready") != "true":
                if time.monotonic() > deadline:
                    self.fail(evaluate("document.body?.innerText"))
                time.sleep(0.05)

        cdp("Page.navigate", {"url": self.url})
        ready()
        self.assertEqual(evaluate("state().count"), 0)
        result = evaluate("""(() => {
          const check = (value, message) => { if (!value) throw new Error(message); };
          const click = (x,y) => {
            const r=canvas.getBoundingClientRect();
            canvas.dispatchEvent(new PointerEvent('pointerdown', {
              clientX:r.left+x*r.width/W,clientY:r.top+y*r.height/H,button:0,bubbles:true
            }));
          };
          window.testPolygon = (x,y,w,h) => {
            click(x,y);click(x+w,y);click(x+w,y+h);click(x,y+h);$('close').click();
          };
          testPolygon(10,10,20,20);check(state().count===400,'first region '+state().count);
          testPolygon(50,50,10,10);check(state().count===500,'disconnected region');
          $('erase').click();testPolygon(15,15,10,10);check(state().count===400,'erase hole');
          $('undo').click();check(state().count===500,'undo');
          $('redo').click();check(state().count===400,'redo');
          $('add').click();$('zoom').value='200';$('zoom').dispatchEvent(new Event('input'));
          testPolygon(100,100,10,10);check(state().count===500,'zoom coordinates');
          check(canvas.width===574 && canvas.height===434,'native resolution');
          window.confirm=()=>true;$('reset').click();check(state().count===0,'reset');
          $('undo').click();check(state().count===500,'undo reset');
          $('erase').click();click(5,5);$('frame-193').click();$('add').click();
          $('frame-0').click();check(mode==='erase' && state().draft.length===1,'per-frame draft tool');
          $('cancel').click();check(!$('save').disabled,'save available');
          return {count:state().count,zoom};
        })()""")
        self.assertEqual(result, {"count": 500, "zoom": 2})
        evaluate("$('save').click()")
        deadline = time.monotonic() + 10
        while not evaluate("Boolean(state().view.saved_mask) && !saving"):
            if time.monotonic() > deadline:
                self.fail(evaluate("$('status').textContent"))
            time.sleep(0.05)
        mask, count = read_mask(self.output / "source_masks/000000.png")
        self.assertEqual(count, 500)
        self.assertEqual(mask.mode, "L")
        self.assertEqual(set(np.asarray(mask).ravel()), {0, 255})
        self.assertEqual(evaluate("$('frame-193').click(); state().count"), 0)
        evaluate("testPolygon(20,20,12,12);$('save').click()")
        deadline = time.monotonic() + 10
        while not evaluate("Boolean(state().view.saved_mask) && !saving"):
            if time.monotonic() > deadline:
                self.fail(evaluate("$('status').textContent"))
            time.sleep(0.05)
        self.assertEqual(read_mask(self.output / "source_masks/000193.png")[1], 144)
        evaluate("document.body.dataset.ready='reloading'")
        cdp("Page.reload", {})
        ready()
        self.assertEqual(evaluate("[states.get(0).count,states.get(193).count]"), [500, 144])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(validate_directory(self.output / "source_masks"))


if __name__ == "__main__":
    unittest.main()
