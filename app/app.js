"use strict";
const $ = (id) => document.getElementById(id),
  all = (q) => Array.from(document.querySelectorAll(q)),
  v = $("video");
const paths = {
  help: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M9 9a3 3 0 1 1 4 2.8c-1 .5-1 1-1 2.2M12 17v.1",
  folder: "M3 18V6q0-2 2-2h5l2 3h8q1 0 1 2M3 19h16l3-8H6l-3 8z",
  export: "M12 3v13m-5-5 5 5 5-5M3 16v4h18v-4",
  off: "M12 2v10M6 5a9 9 0 1 0 12 0",
  eye: "M2 12Q12-3 22 12 12 27 2 12ZM15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0",
  play: "M6 3l14 9-14 9z",
  pause: "M8 4v16m8-16v16",
  back: "M4 5v14M20 5 8 12l12 7z",
  next: "M20 5v14M4 5l12 7-12 7z",
  sound: "M3 9h4l5-5v16l-5-5H3zM15 8q5 4 0 8M18 5q8 7 0 14",
  mute: "M3 9h4l5-5v16l-5-5H3zM16 9l6 6m-6 0 6-6",
  expand: "M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6",
  draw: "M3 7V3h4m10 0h4v4M3 17v4h4M3 11v2M11 3h2M11 11l5 11 1-5 5-1z",
  undo: "M8 4 3 9l5 5M3 9h11a6 6 0 0 1 0 12h-2",
  scan: "M3 8V3h5m8 0h5v5m0 8v5h-5m-8 0H3v-5M2 12h20",
  info: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 11v6m0-10v.1",
};
function icon(name) {
  return (
    '<svg viewBox="0 0 24 24" fill="' +
    (name === "play" ? "currentColor" : "none") +
    '" stroke="currentColor" stroke-width="1.9" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="' +
    paths[name] +
    '"/></svg>'
  );
}
all("[data-i]").forEach((x) => (x.innerHTML = icon(x.dataset.i)));
let info,
  items = [],
  historyStack = [],
  pick = null,
  pane = "detect",
  timer,
  drag,
  hold = false,
  previewMuted = false,
  paging = 65,
  saved = Promise.resolve(),
  savingError = null,
  locked = false;
let coverage = null;
let sorted = [],
  active = [],
  cursor = 0,
  lastT = -1,
  lastBoxes = "",
  lastFilter = "",
  nowAudio = false;
function msg(message) {
  $("toast").textContent = message;
  $("toast").hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => ($("toast").hidden = true), 4400);
}
function modal(title, paragraphs, buttons = [["Fermer"]]) {
  $("modalTitle").textContent = title;
  $("modalBody").replaceChildren();
  $("buttons").replaceChildren();
  for (let t of paragraphs) {
    let p = document.createElement("p");
    p.textContent = t;
    $("modalBody").append(p);
  }
  buttons.forEach(([label, fn], i) => {
    let b = document.createElement("button");
    b.textContent = label;
    if (i === buttons.length - 1) b.className = "primary";
    b.onclick = () => {
      $("modal").close();
      if (fn) fn();
    };
    $("buttons").append(b);
  });
  if (!$("modal").open) $("modal").showModal();
}
function error(e) {
  locked = false;
  $("progress").close();
  modal("Opération interrompue", [e.message || String(e)]);
}
async function post(action, params = {}) {
  const r = await fetch(action, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-EPG": "1" },
    body: JSON.stringify({ key: info?.key, ...params }),
  });
  if (!r.ok) {
    let d = await r.json().catch(() => ({}));
    throw Error(d.error || "Le studio est fermé. Relancez EPG Masque.");
  }
  return r.json();
}
const clamp = (t, m = info.duration) => Math.min(m, Math.max(0, t)),
  pad = (x) => String(Math.floor(x)).padStart(2, "0");
function stamp(t, precise = false) {
  t = Math.max(0, t || 0);
  let a = Math.floor(t / 3600),
    b = Math.floor(t / 60) % 60,
    c = Math.floor(t) % 60;
  return (
    (a ? pad(a) + ":" : "") +
    pad(b) +
    ":" +
    pad(c) +
    (precise
      ? "." + String(Math.floor((t % 1) * 1000 + 0.00001)).padStart(3, "0")
      : "")
  );
}
function parse(s) {
  let parts = s.trim().replace(",", ".").split(":");
  if (parts.length > 3 || !parts.every((t) => /^\d+(\.\d+)?$/.test(t)))
    return NaN;
  return parts.reduce((acc, val) => acc * 60 + Number(val), 0);
}
const audio = (m) => m.kind === "Silence";
function tab(t) {
  pane = t;
  all("[data-tab]").forEach((b) => {
    b.classList.toggle("on", b.dataset.tab === t);
    b.setAttribute("aria-pressed", String(b.dataset.tab === t));
  });
  all(".pane").forEach((x) => (x.hidden = x.id !== t));
  renderList();
}
all("[data-tab]").forEach((b) => (b.onclick = () => tab(b.dataset.tab)));
function save() {
  if (!info) return;
  const payload = {
    key: info.key,
    items: items.slice(),
    blur: $("style").value === "blur",
    silent: $("silent").checked,
  };
  $("sync").textContent = "Enregistrement…";
  saved = saved
    .then(() => post("save", payload))
    .then(() => {
      savingError = null;
      $("sync").textContent = "Enregistré sur ce PC";
    })
    .catch((e) => {
      savingError = e;
      $("sync").textContent = "Échec de l’enregistrement";
      msg(e.message);
    });
  return saved;
}
function undoPoint() {
  historyStack.push(items.slice());
  if (historyStack.length > 15) historyStack.shift();
}
function change() {
  refresh();
  save();
}
$("undo").onclick = () => {
  if (historyStack.length) {
    items = historyStack.pop();
    pick = null;
    change();
  }
};
function fit() {
  if (!info) return;
  let m = $("monitor"),
    s = $("screen"),
    scale = Math.min(m.clientWidth / info.w, m.clientHeight / info.h);
  s.style.width = info.w * scale + "px";
  s.style.height = info.h * scale + "px";
  s.style.margin = "auto";
}
new ResizeObserver(fit).observe($("monitor"));
function load(data) {
  let replace = info?.key !== data.video?.key;
  info = data.video;
  items = data.items || [];
  pick = null;
  historyStack = [];
  paging = 65;
  if (!info) return;
  coverage = data.coverage;
  $("review").hidden = false;
  if (replace) {
    v.pause();
    v.src = "video/" + info.key;
    v.load();
    $("terms").value = "";
    $("filter").value = "all";
    $("speed").value = "1";
    previewMuted = false;
  }
  $("name").textContent = info.name;
  $("spec").textContent = [
    info.w + " × " + info.h,
    stamp(info.duration),
    info.fps + " i/s",
    info.audio ? "Avec audio" : "Sans audio",
  ].join("   ·   ");
  $("empty").hidden = true;
  $("screen").hidden = false;
  $("total").textContent = stamp(info.duration);
  $("seek").max = info.duration;
  $("silent").checked = data.silent;
  $("style").value = data.blur ? "blur" : "solid";
  $("sync").textContent = items.length
    ? "Projet local chargé"
    : "Source originale intacte";
  all(".ctl,#peek,#seek").forEach((b) => (b.disabled = false));
  $("mute").disabled = $("sound").disabled = $("silent").disabled = !info.audio;
  $("scaninfo").textContent =
    (data.scanned
      ? "Dernière analyse de " +
        stamp(data.scanned[0]) +
        " à " +
        stamp(data.scanned[1]) +
        ". "
      : "") +
    "Vérifiez les passages rapides, les noms isolés et les images entre les détections.";
  fit();
  refresh();
}
async function openFile(demo = false) {
  if (locked) return;
  v.pause();
  locked = true;
  try {
    await saved;
    if (savingError) throw savingError;
    const r = await post(demo ? "demo" : "open");
    load(r.data);
    tab("detect");
  } catch (e) {
    error(e);
  } finally {
    locked = false;
  }
}
$("open").onclick = $("choose").onclick = () => openFile();
$("demo").onclick = () => openFile(true);
function coverageLabel() {
  if (!coverage) return "";
  if (coverage.gaps.length === 0)
    return "Échantillonnage terminé. Contrôlez encore les images entre les détections.";
  const [a, b] = coverage.gaps[0];
  return (
    "Passage sans analyse de " + stamp(a, true) + " à " + stamp(b, true) + "."
  );
}
function review() {
  if (!info || !coverage) return;
  const ratio = coverage.seconds / info.duration;
  const next = coverage.gaps[0];
  $("sampleText").textContent =
    "Durée analysée · " +
    stamp(coverage.seconds) +
    " / " +
    stamp(info.duration);
  $("samplePct").textContent =
    (next ? Math.min(99, Math.floor(100 * ratio)) : 100) + " %";
  $("sampleBar").value = ratio;
  const count = items.filter((m) => !audio(m)).length;
  $("visualSummary").textContent = count
    ? count +
      " zone" +
      (count === 1 ? "" : "s") +
      ($("style").value === "blur" ? " · flou" : " · opaque")
    : "Sans masque";
  $("soundSummary").textContent = !info.audio
    ? "Sans piste"
    : $("silent").checked
      ? "Retiré"
      : items.some(audio)
        ? items.filter(audio).length + " coupure(s)"
        : "Conservé";
  $("gap").textContent = next
    ? "Voir à " + stamp(next[0])
    : "Revoir depuis le début";
  $("gap").title = coverageLabel();
  $("gap").onclick = () => {
    v.pause();
    jump(next ? next[0] : 0);
    tab("detect");
    msg(coverageLabel());
  };
}
function refresh() {
  review();
  $("num").textContent = items.filter((m) => !audio(m)).length;
  $("undo").disabled = !historyStack.length;
  $("blurwarn").hidden = $("style").value !== "blur";
  $("export").disabled = !info || (!items.length && !$("silent").checked);
  sorted = items
    .map((m, i) => ({ ...m, idx: i }))
    .sort((a, b) => a.start - b.start);
  lastT = -1;
  lastBoxes = "*";
  lastFilter = "";
  $("marks").replaceChildren();
  if (info) {
    for (let type of [false, true]) {
      let ranges = [];
      for (let m of sorted.filter((m) => audio(m) === type)) {
        let q = ranges[ranges.length - 1];
        if (q && q[1] >= m.start) q[1] = Math.max(q[1], m.end);
        else ranges.push([m.start, m.end]);
      }
      for (let [a, b] of ranges) {
        let x = document.createElement("span");
        if (type) x.className = "audio";
        x.style.left = (a / info.duration) * 100 + "%";
        x.style.width = ((b - a) / info.duration) * 100 + "%";
        $("marks").append(x);
      }
    }
  }
  draw();
  renderList();
}
function position(el, [x, y, r, b]) {
  Object.assign(el.style, {
    left: (x / info.w) * 100 + "%",
    top: (y / info.h) * 100 + "%",
    width: ((r - x) / info.w) * 100 + "%",
    height: ((b - y) / info.h) * 100 + "%",
  });
}
function draw() {
  if (!info) return;
  const t = v.currentTime;
  if (t < lastT || lastT < 0) {
    active = [];
    cursor = 0;
  }
  while (cursor < sorted.length && sorted[cursor].start <= t + 0.00001)
    active.push(sorted[cursor++]);
  active = active.filter((m) => m.end >= t - 0.00001);
  lastT = t;
  let vis = active.filter((m) => !audio(m));
  let sig = vis.map((m) => m.idx).join(",") + "/" + pick + "/" + hold;
  if (sig !== lastBoxes) {
    lastBoxes = sig;
    $("cover").replaceChildren();
    if (!hold)
      for (let m of vis) {
        const el = document.createElement("div");
        el.className =
          "box" +
          (m.idx === pick ? " active" : "") +
          ($("style").value === "blur" ? " blurred" : "");
        position(el, m.box);
        $("cover").append(el);
      }
    $("seen").textContent = hold
      ? "Original"
      : vis.length
        ? vis.length + " zone" + (vis.length === 1 ? "" : "s")
        : "Sans masque";
    if (pane === "zones" && $("filter").value === "now" && lastFilter !== sig) {
      lastFilter = sig;
      renderList(false);
    }
  }
  nowAudio = previewMuted || $("silent").checked || active.some(audio);
  if (v.muted !== nowAudio) v.muted = nowAudio;
  if ($("sound").dataset.muted !== String(nowAudio)) {
    $("sound").dataset.muted = nowAudio;
    $("sound").innerHTML = icon(nowAudio ? "mute" : "sound");
  }
  $("current").textContent = stamp(t);
  $("seek").value = t;
}
function tick() {
  draw();
  if (!v.paused) requestAnimationFrame(tick);
}
v.onplay = () => {
  $("play").innerHTML = icon("pause");
  tick();
};
v.onpause = () => {
  $("play").innerHTML = icon("play");
  draw();
};
v.onseeked = v.ontimeupdate = draw;
v.onloadedmetadata = fit;
v.onerror = () =>
  modal("Lecture indisponible", [
    "Utilisez Microsoft Edge ou Chrome avec une capture H.264. Le son AAC est recommandé.",
  ]);
function play() {
  if (info) {
    if (v.paused) v.play().catch((e) => msg(e.message));
    else v.pause();
  }
}
function jump(t) {
  if (info) {
    v.currentTime = clamp(t);
    draw();
  }
}
$("play").onclick = play;
$("back").onclick = () => jump(v.currentTime - 5);
$("next").onclick = () => jump(v.currentTime + 5);
$("speed").onchange = () => (v.playbackRate = +$("speed").value);
$("sound").onclick = () => {
  previewMuted = !previewMuted;
  draw();
};
$("seek").oninput = () => jump(+$("seek").value);
$("full").onclick = () => $("monitor").requestFullscreen();
$("peek").onpointerdown = (e) => {
  e.preventDefault();
  hold = true;
  draw();
};
function release() {
  if (hold) {
    hold = false;
    draw();
  }
}
window.addEventListener("pointerup", release);
window.addEventListener("pointercancel", release);
window.addEventListener("blur", release);
document.addEventListener("keydown", (e) => {
  if (
    !info ||
    locked ||
    document.querySelector("dialog[open]") ||
    /INPUT|TEXTAREA|SELECT|BUTTON/.test(document.activeElement.tagName)
  )
    return;
  if (e.code === "Space") {
    e.preventDefault();
    play();
  }
  if (e.code === "ArrowRight" || e.code === "ArrowLeft") {
    e.preventDefault();
    v.pause();
    jump(
      v.currentTime +
        (e.code === "ArrowLeft" ? -1 : 1) *
          (e.shiftKey ? 5 : 1 / (info.fps || 25)),
    );
  }
});
function point(e) {
  let z = $("screen").getBoundingClientRect();
  return [
    Math.round(clamp(((e.clientX - z.left) * info.w) / z.width, info.w)),
    Math.round(clamp(((e.clientY - z.top) * info.h) / z.height, info.h)),
  ];
}
function coords(e) {
  let [x, y] = drag,
    [r, b] = point(e);
  return [Math.min(x, r), Math.min(y, b), Math.max(x, r), Math.max(y, b)];
}
$("screen").onpointerdown = (e) => {
  if (e.button !== 0 || locked) return;
  v.pause();
  drag = point(e);
  $("screen").setPointerCapture(e.pointerId);
  $("selection").hidden = false;
  position($("selection"), coords(e));
};
$("screen").onpointermove = (e) => {
  if (drag) position($("selection"), coords(e));
};
$("screen").onpointercancel = () => {
  drag = null;
  $("selection").hidden = true;
};
$("screen").onpointerup = (e) => {
  if (!drag) return;
  let q = coords(e);
  drag = null;
  $("selection").hidden = true;
  if (q[2] - q[0] < 4 || q[3] - q[1] < 4) {
    if (document.fullscreenElement) play();
    return;
  }
  if (document.fullscreenElement) document.exitFullscreen();
  add("Zone", q);
};
function add(kind, box) {
  if (!info) return;
  v.pause();
  undoPoint();
  let a =
    kind === "Silence"
      ? Math.max(0, Math.min(v.currentTime, info.duration - 0.1))
      : 0;
  items.push({
    kind,
    box,
    start: a,
    end: kind === "Silence" ? Math.min(info.duration, a + 5) : info.duration,
    auto: false,
  });
  pick = items.length - 1;
  $("filter").value = "all";
  tab(kind === "Silence" ? "audio" : "zones");
  change();
}
const presets = {
  title: ["Titre Access", 0, 0, 1, 0.036],
  zoom: ["Vignette", 0.82, 0.15, 0.97, 0.304],
  sheet: ["Données", 0.116, 0.195, 1, 0.92],
  all: ["Écran", 0, 0, 1, 1],
};
all(".preset").forEach(
  (el) =>
    (el.onclick = () => {
      const [k, ...q] = presets[el.dataset.p];
      add(
        k,
        q.map((n, i) => Math.round(n * (i % 2 ? info.h : info.w))),
      );
    }),
);
$("silent").onchange = $("style").onchange = change;
$("mute").onclick = () => add("Silence");
$("filter").onchange = () => {
  paging = 65;
  renderList(false);
};
$("more").onclick = () => {
  paging += 65;
  renderList(false);
};
$("clear").onclick = () =>
  modal(
    "Retirer les détections ?",
    ["Les ajouts manuels sont conservés."],
    [
      ["Retour"],
      [
        "Retirer",
        () => {
          undoPoint();
          items = items.filter((m) => !m.auto);
          pick = null;
          change();
        },
      ],
    ],
  );
function edit(m, el) {
  el.replaceChildren();
  el.hidden = !m;
  if (!m) return;
  el.innerHTML =
    '<div class="row"><b></b><button class="small plain danger">Supprimer</button></div><div class="times"><label>Début<input id="a" type="text"><button class="plain">Au curseur</button></label><label>Fin<input id="b" type="text"><button class="plain">Au curseur</button></label></div><div class="row"><button class="small">Toute la vidéo</button><button class="small primary">Appliquer</button></div>';
  el.querySelector("b").textContent = m.kind;
  const [del, a, b, whole, apply] = el.querySelectorAll("button");
  $("a").value = stamp(m.start, true);
  $("b").value = stamp(m.end, true);
  a.onclick = () => {
    $("a").value = stamp(v.currentTime, true);
  };
  b.onclick = () => {
    $("b").value = stamp(v.currentTime, true);
  };
  whole.onclick = () => {
    $("a").value = "00:00";
    $("b").value = stamp(info.duration, true);
    apply.click();
  };
  apply.onclick = () => {
    const start = parse($("a").value),
      end = parse($("b").value);
    if (!(start >= 0 && end > start && end <= info.duration + 0.002)) {
      msg("Vérifiez le début et la fin. Format mm:ss ou hh:mm:ss.");
      return;
    }
    undoPoint();
    items[pick] = {
      ...m,
      start,
      end: Math.min(end, info.duration),
      auto: false,
    };
    change();
    msg("Durée enregistrée");
  };
  del.onclick = () => {
    undoPoint();
    items.splice(pick, 1);
    pick = null;
    change();
  };
}
function renderList(editor = true) {
  if (pane === "detect") return;
  let snd = pane === "audio",
    l = $(snd ? "alist" : "list"),
    m = items[pick],
    flt = $("filter").value;
  if (editor) {
    edit(null, $(snd ? "edit" : "aedit"));
    edit(m && audio(m) === snd ? m : null, $(snd ? "aedit" : "edit"));
  }
  let found = sorted.filter(
    (m) =>
      audio(m) === snd &&
      (snd ||
        flt === "all" ||
        (flt === "now"
          ? m.start <= v.currentTime && m.end >= v.currentTime
          : flt === "auto"
            ? m.auto
            : !m.auto)),
  );
  l.replaceChildren();
  if (!found.length) {
    let p = document.createElement("p");
    p.textContent = snd ? "Aucun silence ajouté." : "Aucune zone à afficher.";
    l.append(p);
  }
  for (let m of found.slice(0, snd ? undefined : paging)) {
    let b = document.createElement("button");
    if (m.idx === pick) b.className = "sel";
    b.innerHTML = "<div><b></b><small></small></div><span></span>";
    b.querySelector("b").textContent = m.kind;
    b.querySelector("small").textContent = m.auto ? "Automatique" : "Manuel";
    b.querySelector("span").textContent = stamp(m.start) + " – " + stamp(m.end);
    b.onclick = () => {
      v.pause();
      pick = m.idx;
      jump(m.start + Math.min((m.end - m.start) / 2, 1.5));
      renderList();
    };
    l.append(b);
  }
  if (!snd) {
    $("more").hidden = found.length <= paging;
    $("clear").disabled = !items.some((m) => m.auto);
  }
}
async function follow() {
  locked = true;
  $("progress").showModal();
  $("cancel").disabled = false;
  $("stat").textContent = "Préparation…";
  $("bar").value = 0;
  $("estimate").textContent = "";
  try {
    for (;;) {
      let j = await post("status");
      let scan = j.kind === "scan";
      $("jobtitle").textContent = scan ? "Analyse locale" : "Création du MP4";
      if (j.state !== "running") {
        $("progress").close();
        locked = false;
        if (j.state === "error") throw Error(j.error);
        if (j.state === "stopped") {
          msg("Traitement arrêté. La source reste intacte.");
          return;
        }
        if (scan) {
          const r = await post("project");
          load(r.data);
          tab("zones");
          msg(
            j.result
              ? j.result +
                  (j.result === 1 ? " détection." : " détections.") +
                  " Vérifiez les zones et les passages intermédiaires."
              : "Rien de détecté. Vérifiez la source et tracez les zones à la main.",
          );
        } else
          modal(
            "Copie MP4 enregistrée",
            [
              j.name,
              "Regardez le fichier exporté avec le son avant de le publier.",
            ],
            j.desktop
              ? [
                  ["Fermer"],
                  ["Dossier", () => post("folder").catch(error)],
                  ["Lire la copie", () => post("play").catch(error)],
                ]
              : [["Fermer"]],
          );
        return;
      }
      $("bar").value = j.progress;
      $("stat").textContent =
        Math.floor(j.progress * 100) +
        " %   ·   " +
        j.count +
        (scan
          ? " images analysées   ·   " + j.n + " zones"
          : " images encodées");
      $("estimate").textContent =
        j.progress > 0.01 && j.elapsed > 3
          ? "Temps restant estimé  " + stamp(j.elapsed * (1 / j.progress - 1))
          : "Gardez le studio ouvert pendant le traitement.";
      await new Promise((r) => setTimeout(r, 600));
    }
  } catch (e) {
    error(e);
  }
}
async function start(kind, short = false) {
  if (!info || locked) return;
  v.pause();
  locked = true;
  try {
    await save();
    if (savingError) throw savingError;
    let a = short ? Math.min(v.currentTime, Math.max(0, info.duration - 1)) : 0;
    let r = await post(
      kind,
      kind === "scan"
        ? {
            step: +$("step").value,
            rows: $("rows").checked,
            terms: $("terms").value,
            faces: $("faces").checked,
            start: a,
            end: short ? Math.min(info.duration, a + 60) : info.duration,
          }
        : {},
    );
    if (r.cancelled) {
      locked = false;
      return;
    }
    follow();
  } catch (e) {
    error(e);
  }
}
function scan(short) {
  if (items.some((m) => m.auto))
    modal(
      "Relancer l’analyse ?",
      [
        "Les détections automatiques de la plage analysée seront remplacées. Les corrections manuelles seront conservées.",
      ],
      [["Retour"], ["Analyser", () => start("scan", short)]],
    );
  else start("scan", short);
}
$("scan").onclick = () => scan(false);
$("test").onclick = () => scan(true);
$("export").onclick = () => {
  let n = items.filter((m) => !audio(m)).length;
  modal(
    "Exporter une copie MP4",
    [
      coverageLabel(),
      n
        ? n +
          " zone(s) · " +
          ($("style").value === "blur"
            ? "Flou fort, moins sûr que le masque opaque."
            : "Masques opaques.")
        : "Attention, aucune zone visuelle ne sera masquée.",
      !info.audio || $("silent").checked
        ? "Copie sans son."
        : "Piste audio conservée. Silences ajoutés : " +
          items.filter(audio).length +
          ".",
      "Vérifiez aussi les transitions et les paroles. Choisissez un nouveau nom pour la copie.",
    ],
    [
      ["Retour"],
      [
        coverage?.gaps.length
          ? "Exporter malgré les passages non analysés"
          : "Choisir le fichier",
        () => start("export"),
      ],
    ],
  );
};
$("progress").oncancel = (e) => e.preventDefault();
$("cancel").onclick = () => {
  post("cancel").catch(error);
  $("cancel").disabled = true;
};
$("help").onclick = () =>
  modal("Utiliser EPG Masque", [
    "1. Ouvrez une capture H.264 ou essayez la démo fictive de 15 secondes. Les médias restent sur votre PC.",
    "2. Lancez un test puis analysez la vidéo entière. Ajoutez les noms isolés dans les mots à masquer. Les cases prédéfinies reprennent une mise en page Access, à contrôler visuellement.",
    "3. Tracez les zones manquantes, réglez leur début et leur fin puis cliquez sur Appliquer. Faites une pause et utilisez les flèches pour avancer ou reculer d’environ une image.",
    "4. Au besoin, ajoutez des silences dans Audio. Exportez et vérifiez le résultat. Le flou de l’aperçu est approximatif. Les réglages des zones sont conservés localement.",
  ]);
$("exit").onclick = () =>
  modal(
    "Fermer le studio ?",
    [
      "Les zones enregistrées seront rechargées à la prochaine ouverture du même fichier.",
    ],
    [
      ["Retour"],
      [
        "Quitter",
        async () => {
          await saved;
          if (savingError) return error(savingError);
          await post("quit");
          document.body.textContent =
            "Studio fermé. Vous pouvez fermer cet onglet.";
        },
      ],
    ],
  );
all(".ctl").forEach((b) => (b.disabled = true));
tab("detect");
post("project")
  .then((r) => {
    load(r.data);
    if (r.job.state === "running") follow();
  })
  .catch(error);
setInterval(() => {
  if (!locked)
    post("status").catch(() => {
      $("sync").textContent = "Studio déconnecté";
    });
}, 30000);
