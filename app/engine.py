"""EPG | Local screen-recording redaction. Coordinates are source pixels."""

from pathlib import Path
import os, re, math, unicodedata, hashlib, threading, contextlib
from fractions import Fraction
from concurrent.futures import ThreadPoolExecutor
from collections import deque

os.environ["OMP_THREAD_LIMIT"] = "1"
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["OPENCV_OPENCL_RUNTIME"] = "disabled"
import numpy as np
import av, cv2, tesserocr

cv2.setNumThreads(1)
ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
# Native Windows libraries can have trouble with accented parent directory names.
MODEL_DIR = Path("data") if os.name == "nt" and Path.cwd() == ROOT else DATA


class Stop(Exception):
    pass


def check(cancel):
    if cancel.is_set():
        raise Stop()


def norm(s):
    return "".join(
        c
        for c in unicodedata.normalize("NFD", s.casefold())
        if not unicodedata.combining(c)
    )


def compact(s):
    return "".join(c for c in norm(s) if c.isalnum())


def frame_time(f):
    if f.pts is None:
        raise ValueError("Horodatage manquant. Convertissez la source en MP4 H.264.")
    return float(f.pts * f.time_base)


@contextlib.contextmanager
def source(path):
    with (
        open(path, "rb") as handle,
        av.open(
            handle,
            mode="r",
            format="mov",
            options={"enable_drefs": "0", "use_absolute_path": "0"},
        ) as c,
    ):
        if not c.streams.video:
            raise ValueError("Aucune piste vidéo.")
        s = c.streams.video[0]
        s.thread_type = "AUTO"
        s.thread_count = 3
        yield c, s


def fingerprint(p):
    m = p.stat()
    h = hashlib.sha256(f"{m.st_size}:{m.st_mtime_ns}".encode())
    with p.open("rb") as fh:
        for o in (0, m.st_size // 2, max(0, m.st_size - 65536)):
            fh.seek(o)
            h.update(fh.read(65536))
    return h.hexdigest()


def probe(p):
    with source(p) as (c, v):
        if v.codec_context.name != "h264":
            raise ValueError("Utilisez une capture MP4 avec vidéo H.264 (AVC).")
        if not c.duration or c.duration <= 0:
            raise ValueError("Durée inconnue. Vérifiez le fichier MP4.")
        if v.width * v.height > 10000000 or v.width % 2 or v.height % 2:
            raise ValueError("Utilisez une résolution paire, jusqu’à 4K.")
        f = next(iter(c.decode(video=0)), None)
        if f is None or f.rotation:
            raise ValueError(
                "Source vide ou tournée. Utilisez une capture sans rotation."
            )
        if abs(frame_time(f)) > 0.25 or abs((c.start_time or 0) / av.time_base) > 0.25:
            raise ValueError(
                "Décalage de départ supérieur à 0,25 s. Normalisez la capture en MP4 avant le montage."
            )
        return dict(
            name=p.name,
            w=v.width,
            h=v.height,
            duration=c.duration / av.time_base,
            fps=round(float(v.average_rate or v.guessed_rate or 25), 3),
            audio=bool(c.streams.audio),
            key=fingerprint(p),
        )


def box(x, y, r, b, w, h, p=0):
    return [
        max(0, int(x - p)),
        max(0, int(y - p)),
        min(w, math.ceil(r + p)),
        min(h, math.ceil(b + p)),
    ]


def bounds(items):
    return (
        min(i[1] for i in items),
        min(i[2] for i in items),
        max(i[3] for i in items),
        max(i[4] for i in items),
    )


def lines(words):
    groups = []
    for wd in sorted(words, key=lambda t: (t[2] + t[4], t[1])):
        cy = (wd[2] + wd[4]) / 2
        if groups and abs(cy - groups[-1][0]) < max(5, (wd[4] - wd[2]) * 0.62):
            groups[-1][1].append(wd)
        else:
            groups.append((cy, [wd]))
    return [sorted(g, key=lambda wd: wd[1]) for _, g in groups]


HEAD = re.compile(
    r"^(?:nom|prenom|name|surname|firstname|lastname|cin|cnie|cni|carte|matricule|matrice|tel|telephone|phone|portable|gsm|courriel|mail|email|adresse|password|passeport|passport|photo|identifiant|mobile|whatsapp|iban|naissance|salaire|salary|etudiant|beneficiaire|client|employe|contact|utilisateur|login|username)s?$"
)
SECRET = re.compile(
    r"(?:mot\s*de\s*passe|password|passwd|secret|cle\s*api|api\s*key|token|code\s*pin|[•●*]{3,})"
)
PATH = re.compile(
    r"(?:[a-z]\s*:\s*[\\/]|\\users\\|\\utilisateurs\\|\.accdb|\.mdb\b|[\\/][^\s]+[\\/][^\s]+)"
)
EMAIL = re.compile(
    r"(?:@|\b[\w.-]+\s*(?:\(at\)|\[at\])\s*\w+\.|\b(?:gmail|outlook|hotmail|yahoo)\s*\.)"
)
ID = re.compile(
    r"(?<![a-z0-9])(?:[a-z]{1,3}[- .]?\d{4,10}|\d{5,})(?![a-z0-9])|(?:\+?\d[ ()/.-]*){7,}"
)
PERSON = re.compile(
    r"\b(?:prenom|nom|name|telephone|tel|cin|login|identifiant|utilisateur|user|matricule|adresse|contact|email)\s*[:=]\s*\S+"
)


def classify(words, w, h, terms, rows=True):
    hits = []
    for row in lines(words):
        txt = norm(" ".join(t[0] for t in row))
        heads = {compact(t[0]) for t in row if HEAD.fullmatch(compact(t[0]))}
        x, y, r, b = bounds(row)
        if (
            rows
            and len(heads) >= 2
            and y < h * 0.87
            and not re.search("texte court|numerique|type de donnees", txt)
        ):
            # Even unrecognised cells and pictures under this header get covered.
            left = max(0, x - int(w * 0.115))
            if w * 0.115 < x < w * 0.25:
                left = int(w * 0.11)
            hits.append(("Tableau", box(left, b - 2, w, h, w, h)))
        # Preserve adjacent menus by breaking at wide gaps.
        chunks = []
        for wd in row:
            if not chunks or wd[1] - chunks[-1][-1][3] > max(38, (wd[4] - wd[2]) * 3.1):
                chunks.append([])
            chunks[-1].append(wd)
        for chunk in chunks:
            s = norm(" ".join(t[0] for t in chunk))
            c = compact(s)
            l, t, rr, bb = bounds(chunk)
            pad = max(8, (bb - t) * 0.65)
            if SECRET.search(s):
                k = "Secret"
                rr = w
            elif EMAIL.search(s):
                k = "E-mail"
                l -= w * 0.075
                rr += w * 0.075
            elif PATH.search(s):
                k = "Chemin"
                l = 0
                rr = w
            elif any(q in c for q in terms):
                k = "Mot ciblé"
            elif ID.search(s) or ID.search(s.replace(" ", "")):
                k = "N° / CIN"
            elif PERSON.search(s):
                k = "Identité"
            else:
                continue
            if rows and k not in ("Chemin", "Secret") and h * 0.11 < t < h * 0.95:
                l = 0
                rr = w
            hits.append((k, box(l, t, rr, bb, w, h, pad)))
        if SECRET.search(txt) or any(
            re.search(
                r"^(?:nom|prenom|matricule|telephone|cin|email|identifiant|login|user)\s*[:=]$",
                norm(it[0]),
            )
            for it in row
        ):
            hits.append(("Formulaire", box(x, y, w, b, w, h, 10)))
    # Drop exact duplicates and rectangles fully covered by a larger mask.
    kept = []
    for k, q in sorted(hits, key=lambda z: -(z[1][2] - z[1][0]) * (z[1][3] - z[1][1])):
        if not any(
            a <= q[0] and b <= q[1] and r >= q[2] and d >= q[3]
            for _, (a, b, r, d) in kept
        ):
            kept.append((k, q))
    return kept


class Reader:
    def __init__(self, opts):
        self.opts = opts
        self.terms = [
            compact(s)
            for s in opts.get("terms", "")[:3000].splitlines()
            if len(compact(s)) >= 2
        ]
        self.api = tesserocr.PyTessBaseAPI(
            path=str(MODEL_DIR), lang="fra+eng", psm=tesserocr.PSM.SPARSE_TEXT
        )
        self.api.SetVariable("classify_enable_learning", "0")
        self.api.SetVariable("user_defined_dpi", "125")
        self.face = None
        if opts.get("faces", True):
            self.face = cv2.FaceDetectorYN.create(
                str(MODEL_DIR / "face.onnx"), "", (320, 320), 0.72, 0.3, 500
            )

    def inspect(self, img):
        h, w = img.shape
        # Remove long grid strokes to separate Access cells for sparse OCR.
        edges = cv2.threshold(img, 188, 255, cv2.THRESH_BINARY_INV)[1]
        hor = cv2.morphologyEx(
            edges,
            cv2.MORPH_OPEN,
            cv2.getStructuringElement(cv2.MORPH_RECT, (max(w // 12, 75), 1)),
        )
        ver = cv2.morphologyEx(
            edges,
            cv2.MORPH_OPEN,
            cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(h // 12, 50))),
        )
        grid = cv2.bitwise_or(hor, ver)
        raw = img.copy()
        raw[(grid != 0) & (img > 80)] = 255
        sc = min(1.45, 2500 / w)
        if sc > 1.02:
            raw = cv2.resize(raw, None, fx=sc, fy=sc, interpolation=cv2.INTER_CUBIC)
        else:
            sc = 1
        a = self.api
        a.SetImageBytes(raw.tobytes(), raw.shape[1], raw.shape[0], 1, raw.shape[1])
        a.Recognize()
        it = a.GetIterator()
        words = []
        if it:
            level = tesserocr.RIL.WORD
            while True:
                try:
                    word = it.GetUTF8Text(level)
                    pos = it.BoundingBox(level)
                    if word and pos and word.strip():
                        words.append([word.strip()] + [round(i / sc) for i in pos])
                except (RuntimeError, UnicodeError):
                    pass
                if not it.Next(level):
                    break
        a.Clear()
        hits = classify(words, w, h, self.terms, self.opts.get("rows", True))
        if self.face is not None:
            scale = min(1, 1152 / w)
            fimg = cv2.cvtColor(
                cv2.resize(img, (round(w * scale), round(h * scale))),
                cv2.COLOR_GRAY2BGR,
            )
            self.face.setInputSize((fimg.shape[1], fimg.shape[0]))
            _, faces = self.face.detect(fimg)
            if faces is not None:
                for f in faces:
                    x, y, ww, hh = f[:4] / scale
                    hits.append(
                        (
                            "Visage",
                            box(
                                x - ww * 0.45,
                                y - hh * 0.65,
                                x + ww * 1.45,
                                y + hh * 1.35,
                                w,
                                h,
                                4,
                            ),
                        )
                    )
        return hits


def scan(p, info, opts, cancel, notify):
    duration = info["duration"]
    start = max(0, min(duration, float(opts.get("start", 0))))
    end = min(duration, float(opts.get("end", duration)))
    step = float(opts.get("step", 1))
    if step not in (0.25, 0.5, 1, 2) or not 0 <= start < end <= duration:
        raise ValueError("Intervalle incorrect.")
    margin = step + 0.35
    nworkers = min(3, max(1, (os.cpu_count() or 2) // 2))
    if info["w"] > 2500:
        nworkers = 1
    local = threading.local()

    def run(img):
        check(cancel)
        if not hasattr(local, "reader"):
            local.reader = Reader(opts)
        return local.reader.inspect(img)

    masks = []
    queue = deque()
    active = []
    count = 0
    last = None

    def consume():
        nonlocal active, count, last
        t, future = queue.popleft()
        if future is not None:
            last = future.result()
            count += 1
        active = [m for m in active if m["end"] >= t - margin]
        for k, q in last:
            match = next(
                (
                    m
                    for m in active
                    if m["kind"] == k
                    and max(abs(a - b) for a, b in zip(m["box"], q)) <= 9
                ),
                None,
            )
            if match:
                bx = match["box"]
                match["box"] = [
                    min(bx[0], q[0]),
                    min(bx[1], q[1]),
                    max(bx[2], q[2]),
                    max(bx[3], q[3]),
                ]
                match["end"] = min(duration, t + margin)
            else:
                m = dict(
                    kind=k,
                    box=q,
                    start=max(0, t - margin),
                    end=min(duration, t + margin),
                    auto=True,
                )
                active.append(m)
                masks.append(m)
        notify(min(0.999, max(0, (t - start) / (end - start))), count, len(masks))

    with source(p) as (c, v), ThreadPoolExecutor(nworkers) as pool:
        if start > 0:
            c.seek(int(start * av.time_base), backward=True)
        target = start
        prev = None
        last_fresh = -999
        last_time = -1
        for f in c.decode(video=0):
            check(cancel)
            t = frame_time(f)
            if t >= end:
                break
            if t < target - 0.001:
                continue
            last_time = t
            target += step
            if target <= t:
                target = t + step
            if f.width != info["w"] or f.height != info["h"]:
                raise ValueError("La résolution de la vidéo change.")
            img = f.to_ndarray(format="gray")
            if (
                prev is None
                or t - last_fresh >= 12
                or cv2.countNonZero(
                    cv2.threshold(cv2.absdiff(img, prev), 27, 255, cv2.THRESH_BINARY)[1]
                )
                >= 22
            ):
                prev = img
                last_fresh = t
                queue.append((t, pool.submit(run, img)))
            else:
                queue.append((t, None))
            if len(queue) >= nworkers * 2:
                consume()
        while queue:
            check(cancel)
            consume()
        if count == 0:
            raise ValueError("Aucune image à analyser dans cet intervalle.")
        if end - last_time > step + 1:
            raise ValueError(
                "La lecture s’est arrêtée avant la fin de la plage demandée."
            )
    return masks


KINDS = {
    "Tableau",
    "Formulaire",
    "Identité",
    "N° / CIN",
    "E-mail",
    "Chemin",
    "Visage",
    "Secret",
    "Mot ciblé",
    "Zone",
    "Titre Access",
    "Vignette",
    "Données",
    "Silence",
    "Écran",
}


def validate(items, info):
    if not isinstance(items, list) or len(items) > 100000:
        raise ValueError("Liste de zones invalide.")
    result = []
    for m in items:
        a, b = map(float, (m["start"], m["end"]))
        if not 0 <= a < b <= info["duration"] + 0.02 or m["kind"] not in KINDS:
            raise ValueError("Plage de temps invalide.")
        obj = dict(start=a, end=b, kind=m["kind"], auto=bool(m.get("auto", False)))
        if m["kind"] != "Silence":
            x, y, r, d = map(int, m["box"])
            if not (0 <= x < r <= info["w"] and 0 <= y < d <= info["h"]):
                raise ValueError("Rectangle invalide.")
            obj["box"] = [x, y, r, d]
        result.append(obj)
    return result


def paint(f, rectangles, blur=False):
    # Work only on a new frame. Never modify reference frames used by the decoder.
    src = f.reformat(format="yuv420p")
    dst = av.VideoFrame(f.width, f.height, "yuv420p")
    for i, (a, b) in enumerate(zip(src.planes, dst.planes)):
        plane = np.ndarray((a.height, a.width), np.uint8, a, strides=(a.line_size, 1))
        target = np.ndarray((b.height, b.width), np.uint8, b, strides=(b.line_size, 1))
        target[:] = plane
        for x, y, r, d in rectangles:
            if i:
                x, y, r, d = x // 2, y // 2, (r + 1) // 2, (d + 1) // 2
            area = target[y:d, x:r]
            if blur:
                # Blur within the protected rectangle only.
                area[:] = soften(area, i)
            else:
                area[:] = (28, 134, 124)[i]
    dst.pts = f.pts
    dst.time_base = f.time_base
    return dst


def soften(area, i):
    h, w = area.shape
    k = 10 if i else 20
    small = cv2.resize(
        area, (max(1, w // k), max(1, h // k)), interpolation=cv2.INTER_AREA
    )
    return cv2.resize(
        cv2.GaussianBlur(small, (5, 5), 1.4), (w, h), interpolation=cv2.INTER_LINEAR
    )


class Timeline:
    def __init__(self, masks):
        self.items = deque(sorted(masks, key=lambda m: m["start"]))
        self.active = []

    def at(self, t):
        while self.items and self.items[0]["start"] <= t + 0.00001:
            self.active.append(self.items.popleft())
        self.active = [m for m in self.active if m["end"] >= t - 0.00001]
        return self.active


def export(p, dest, info, items, opts, cancel, notify):
    items = validate(items, info)
    if not items and not opts.get("silent"):
        raise ValueError("Ajoutez une zone ou un silence.")
    masks = Timeline([m for m in items if "box" in m])
    silent = [m for m in items if m["kind"] == "Silence"]
    if dest.exists():
        raise ValueError("Choisissez un autre nom. Aucun fichier ne sera remplacé.")
    if fingerprint(p) != info["key"]:
        raise ValueError("La source a changé. Rouvrez-la.")
    temp = dest.with_name(".epg-" + os.urandom(8).hex() + ".part")
    done = 0
    duration = info["duration"]
    try:
        with source(p) as (c, v), av.open(str(temp), "w", format="mp4") as out:
            fps = v.average_rate or v.guessed_rate or Fraction(25, 1)
            if not 1 <= float(fps) <= 120:
                fps = Fraction(30, 1)
            vo = out.add_stream(
                "libx264",
                rate=fps,
                options={"preset": "veryfast", "crf": "18", "threads": "4"},
            )
            vo.width, vo.height = info["w"], info["h"]
            vo.pix_fmt = "yuv420p"
            vo.codec_context.time_base = v.time_base
            vo.time_base = v.time_base
            ai = (
                c.streams.audio[0]
                if c.streams.audio and not opts.get("silent")
                else None
            )
            copy = ai is not None and ai.codec_context.name == "aac" and not silent
            if ai is not None:
                if copy:
                    ao = out.add_stream_from_template(ai)
                    ao.metadata.clear()
                else:
                    ao = out.add_stream("aac", rate=48000)
                    ao.layout = "stereo"
                    ao.bit_rate = 160000
                    resample = av.AudioResampler(
                        format="fltp", layout="stereo", rate=48000
                    )

            def audio_frame(af):
                when = frame_time(af)
                if any(
                    m["start"] - 0.08 < when + af.samples / af.sample_rate
                    and m["end"] + 0.08 > when
                    for m in silent
                ):
                    for plane in af.planes:
                        plane.update(bytes(plane.buffer_size))
                out.mux(ao.encode(af))

            for packet in c.demux(*([v, ai] if ai is not None else [v])):
                check(cancel)
                if packet.stream == v:
                    for f in packet.decode():
                        t = frame_time(f)
                        if f.width != info["w"] or f.height != info["h"] or f.rotation:
                            raise ValueError(
                                "Format vidéo variable non pris en charge."
                            )
                        rects = [m["box"] for m in masks.at(t)]
                        vf = paint(f, rects, opts.get("blur", False))
                        out.mux(vo.encode(vf))
                        done += 1
                        if done % 8 == 0:
                            notify(min(0.998, max(0, t / duration)), done, len(rects))
                elif copy:
                    if packet.dts is not None:
                        packet.stream = ao
                        out.mux(packet)
                else:
                    for af in packet.decode():
                        for converted in resample.resample(af):
                            audio_frame(converted)
            if ai is not None and not copy:
                for af in resample.resample(None):
                    audio_frame(af)
                out.mux(ao.encode(None))
            out.mux(vo.encode(None))
            if not done or (v.frames and abs(done - v.frames) > 1):
                raise ValueError("Lecture vidéo incomplète.")
        check(cancel)
        with source(temp) as (c, v):
            if abs((c.duration or 0) / av.time_base - duration) > 1.0 or (
                v.frames and v.frames != done
            ):
                raise ValueError("La vérification de la durée a échoué.")
            if (ai is not None) != bool(c.streams.audio):
                raise ValueError("Vérification audio impossible.")
        if os.name == "nt":
            temp.rename(dest)  # Windows fails when the destination already exists.
        else:
            os.link(temp, dest)
    finally:
        temp.unlink(missing_ok=True)
    return done
