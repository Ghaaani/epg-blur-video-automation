"""EPG Masque | Local browser workspace for Windows 10/11 x64."""

from pathlib import Path
import ctypes, json, os, secrets, sys, threading, time, traceback, re
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlsplit
from coverage_ranges import merge_ranges, summary

APP = Path(__file__).resolve().parent
HOME = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "EPG Masque"
AUTH = "/" + secrets.token_urlsafe(24) + "/"
LOCK = threading.RLock()
cancel = threading.Event()
project = dict(video=None, items=[], silent=False, blur=False, scanned=None)
job = dict(state="idle")
path = lastoutput = None
last_seen = time.monotonic()
DEVMODE = os.name != "nt"


def dialog(save=False):
    if DEVMODE:
        setting = "EPG_OUT" if save else "EPG_IN"
        value = os.environ.get(setting)
        if not value:
            raise ValueError(
                f"Définissez {setting} avant de lancer le studio ou utilisez la démonstration."
            )
        return Path(value).expanduser().resolve()
    import ctypes.wintypes as w

    class OFN(ctypes.Structure):
        _fields_ = [
            ("lStructSize", w.DWORD),
            ("hwndOwner", w.HWND),
            ("hInstance", w.HINSTANCE),
            ("lpstrFilter", w.LPCWSTR),
            ("lpstrCustomFilter", w.LPWSTR),
            ("nMaxCustFilter", w.DWORD),
            ("nFilterIndex", w.DWORD),
            ("lpstrFile", w.LPWSTR),
            ("nMaxFile", w.DWORD),
            ("lpstrFileTitle", w.LPWSTR),
            ("nMaxFileTitle", w.DWORD),
            ("lpstrInitialDir", w.LPCWSTR),
            ("lpstrTitle", w.LPCWSTR),
            ("Flags", w.DWORD),
            ("nFileOffset", w.WORD),
            ("nFileExtension", w.WORD),
            ("lpstrDefExt", w.LPCWSTR),
            ("lCustData", w.LPARAM),
            ("lpfnHook", w.LPVOID),
            ("lpTemplateName", w.LPCWSTR),
            ("pvReserved", w.LPVOID),
            ("dwReserved", w.DWORD),
            ("FlagsEx", w.DWORD),
        ]

    buf = ctypes.create_unicode_buffer(32768)
    if save:
        buf.value = path.stem + "_protege.mp4"
    ofn = OFN()
    ofn.lStructSize = ctypes.sizeof(OFN)
    ofn.lpstrFilter = (
        "Vidéo MP4\0*.mp4\0\0" if save else "Vidéo H.264\0*.mp4;*.mov;*.m4v\0\0"
    )
    ofn.lpstrFile = ctypes.cast(buf, w.LPWSTR)
    ofn.nMaxFile = len(buf)
    ofn.nFilterIndex = 1
    ofn.lpstrTitle = (
        "Enregistrer une nouvelle copie MP4" if save else "Ouvrir une capture vidéo"
    )
    ofn.lpstrDefExt = "mp4"
    ofn.Flags = 0x80000 | 0x800 | 0x8 | 0x4 | (0 if save else 0x1000)
    fn = (
        ctypes.windll.comdlg32.GetSaveFileNameW
        if save
        else ctypes.windll.comdlg32.GetOpenFileNameW
    )
    if fn(ctypes.byref(ofn)):
        if buf.value.startswith("\\\\"):
            raise ValueError("Choisissez un fichier sur un disque local.")
        return Path(buf.value)
    if ctypes.windll.comdlg32.CommDlgExtendedError():
        raise ValueError("Impossible d’ouvrir le sélecteur Windows.")
    return None


def statefile(info):
    return HOME / (info["key"] + ".json")


def persist():
    if path is None:
        return
    # No OCR text, filenames, images or local media paths in saved projects.
    data = {k: v for k, v in project.items() if k != "video"}
    target = statefile(project["video"])
    HOME.mkdir(exist_ok=True, parents=True)
    temp = target.with_suffix("." + secrets.token_hex(5) + ".tmp")
    try:
        temp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf8")
        temp.replace(target)
    finally:
        temp.unlink(missing_ok=True)


def commit_state(updated):
    previous = dict(project)
    project.update(updated)
    try:
        persist()
    except Exception:
        project.clear()
        project.update(previous)
        raise


def snapshot():
    if not project.get("video"):
        return dict(project)
    return dict(
        project, coverage=summary(project["ranges"], project["video"]["duration"])
    )


def openvideo(p):
    global path, project, job, lastoutput
    info = engine.probe(p)
    saved = statefile(info)
    data = {}
    if saved.exists():
        data = json.loads(saved.read_text("utf8"))
        data["items"] = engine.validate(data["items"], info)
    legacy = [data["scanned"]] if data.get("scanned") else []
    ranges = merge_ranges(data.get("ranges", legacy), info["duration"])
    path = p
    project = dict(
        video=info,
        ranges=ranges,
        items=data.get("items", []),
        silent=bool(data.get("silent", False)),
        blur=bool(data.get("blur", False)),
        scanned=data.get("scanned"),
    )
    job = dict(state="idle")
    lastoutput = None


def worker(kind, opts, dest):
    global lastoutput
    last = 0

    def update(frac, count, n):
        nonlocal last
        now = time.monotonic()
        if now - last > 0.15:
            with LOCK:
                job.update(progress=frac, count=count, n=n, elapsed=now - job["begin"])
            last = now

    try:
        if kind == "scan":
            if engine.fingerprint(path) != project["video"]["key"]:
                raise ValueError("La vidéo a changé. Rouvrez le fichier.")
            hits = engine.scan(path, project["video"], opts, cancel, update)
            engine.check(cancel)
            with LOCK:
                # A short test only replaces the automatic portion inside the test interval.
                a, b = opts["start"], opts["end"]
                keep = []
                for m in project["items"]:
                    if not m["auto"] or m["end"] <= a or m["start"] >= b:
                        keep.append(m)
                        continue
                    if m["start"] < a:
                        keep.append(dict(m, end=a))
                    if m["end"] > b:
                        keep.append(dict(m, start=b))
                updated = dict(
                    project,
                    items=sorted(keep + hits, key=lambda m: m["start"]),
                    scanned=[a, b],
                    ranges=merge_ranges(
                        [*project["ranges"], [a, b]], project["video"]["duration"]
                    ),
                )
                commit_state(updated)
                job.update(state="done", progress=1, result=len(hits))
        else:
            result = engine.export(
                path, dest, project["video"], project["items"], opts, cancel, update
            )
            with LOCK:
                lastoutput = dest
                job.update(
                    state="done",
                    progress=1,
                    result=result,
                    name=dest.name,
                    desktop=not DEVMODE,
                )
    except engine.Stop:
        with LOCK:
            job.update(state="stopped")
    except Exception as e:
        if DEVMODE:
            traceback.print_exc()
        with LOCK:
            job.update(state="error", error=str(e) or type(e).__name__)


def launch(kind, opts, dest=None):
    global job
    cancel.clear()
    job = dict(
        state="running",
        kind=kind,
        progress=0,
        count=0,
        n=0,
        begin=time.monotonic(),
        elapsed=0,
    )
    threading.Thread(target=worker, args=(kind, opts, dest), daemon=False).start()


def action(name, arg):
    global last_seen
    last_seen = time.monotonic()
    with LOCK:
        if name == "status":
            return dict(job)
        if name == "project":
            return dict(data=snapshot(), job=job)
        if name == "cancel":
            cancel.set()
            return {}
        if job["state"] == "running":
            raise ValueError("Un traitement est déjà en cours.")
        if name == "quit":
            threading.Thread(target=server.shutdown, daemon=True).start()
            return {}
        if name in ("open", "demo"):
            p = dialog() if name == "open" else engine.DATA / "exemple.mp4"
            if p is not None:
                openvideo(p)
            return dict(data=snapshot())
        if not path or arg.get("key") != project["video"]["key"]:
            raise ValueError("Rouvrez la vidéo.")
        if name == "save":
            commit_state(
                dict(
                    items=engine.validate(arg["items"], project["video"]),
                    silent=bool(arg.get("silent")),
                    blur=bool(arg.get("blur")),
                )
            )
        elif name == "scan":
            start = max(0, float(arg["start"]))
            end = min(float(arg["end"]), project["video"]["duration"])
            launch(
                "scan",
                dict(
                    terms=str(arg.get("terms", "")),
                    rows=bool(arg["rows"]),
                    faces=bool(arg["faces"]),
                    step=float(arg["step"]),
                    start=start,
                    end=end,
                ),
            )
        elif name == "export":
            dest = dialog(True)
            if not dest:
                return dict(cancelled=True)
            if dest.suffix.lower() != ".mp4":
                raise ValueError("Le nom doit se terminer par .mp4.")
            if dest.exists():
                raise ValueError("Ce fichier existe déjà. Choisissez un nouveau nom.")
            launch("export", dict(blur=project["blur"], silent=project["silent"]), dest)
        elif name == "folder" and lastoutput:
            if not DEVMODE:
                os.startfile(str(lastoutput.parent))
        elif name == "play" and lastoutput:
            if not DEVMODE:
                os.startfile(str(lastoutput))
        else:
            raise ValueError("Commande inconnue.")
        return {}


class Local(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "private, no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; script-src 'self'; media-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
        )
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        super().end_headers()

    def route(self):
        url = urlsplit(self.path).path
        if self.headers.get("Host") != host or not url.startswith(AUTH):
            return None
        return url[len(AUTH) :]

    def sendbody(self, payload, typ="application/json; charset=utf-8", code=200):
        data = (
            payload
            if isinstance(payload, bytes)
            else json.dumps(payload, allow_nan=False).encode()
        )
        self.send_response(code)
        self.send_header("Content-Type", typ)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def do_POST(self):
        route = self.route()
        if (
            not route
            or self.headers.get("Origin") != "http://" + host
            or self.headers.get("X-EPG") != "1"
        ):
            self.send_error(403)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 24000000:
                raise ValueError("Taille incorrecte.")
            result = action(route, json.loads(self.rfile.read(size)))
            self.sendbody(result)
        except (ConnectionError, BrokenPipeError):
            pass
        except Exception as e:
            if DEVMODE:
                traceback.print_exc()
            self.sendbody({"error": str(e)}, code=400)

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        global last_seen
        route = self.route()
        assets = {
            "": "text/html; charset=utf-8",
            "app.js": "application/javascript; charset=utf-8",
            "style.css": "text/css; charset=utf-8",
            "mark.svg": "image/svg+xml",
        }
        if route in assets:
            last_seen = time.monotonic()
            self.sendbody((APP / (route or "index.html")).read_bytes(), assets[route])
            return
        with LOCK:
            if path is None or route != "video/" + project["video"]["key"]:
                self.send_error(404)
                return
            p = path
        try:
            with open(p, "rb") as fh:
                size = os.fstat(fh.fileno()).st_size
                a, b = 0, size - 1
                part = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
                if part:
                    if part[1]:
                        a = int(part[1])
                        if part[2]:
                            b = min(b, int(part[2]))
                    elif part[2]:
                        a = max(0, size - int(part[2]))
                    if not 0 <= a <= b < size:
                        self.send_error(416)
                        return
                self.send_response(206 if part else 200)
                self.send_header("Content-Type", "video/mp4")
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Length", str(b - a + 1))
                if part:
                    self.send_header("Content-Range", f"bytes {a}-{b}/{size}")
                self.end_headers()
                if self.command == "HEAD":
                    return
                fh.seek(a)
                left = b - a + 1
                while left:
                    chunk = fh.read(min(left, 262144))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
        except (OSError, ConnectionError):
            return


def idle_timer():
    global last_seen
    while True:
        time.sleep(15)
        if job["state"] == "running":
            last_seen = time.monotonic()
        if time.monotonic() - last_seen > 420:
            server.shutdown()
            return


def main():
    global engine, server, host
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")
    import engine

    engine.av.Codec("libx264", "w")
    server = ThreadingHTTPServer(("127.0.0.1", 0), Local)
    host = "127.0.0.1:" + str(server.server_port)
    url = "http://" + host + AUTH
    threading.Thread(target=idle_timer, daemon=True).start()
    if DEVMODE:
        print(url, flush=True)
    else:
        os.startfile(url)
    with server:
        server.serve_forever()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        if DEVMODE:
            raise
        ctypes.windll.user32.MessageBoxW(
            None,
            "Impossible de lancer EPG Masque. Extrayez le dossier complet sur un disque local.\n\n"
            + str(exc),
            "EPG Masque",
            16,
        )
