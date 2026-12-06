"""Lokal kildekontroll og eksplisitt godkjenning på avsendersiden."""
from collections import deque
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from secrets import token_urlsafe
from time import monotonic
from urllib.parse import parse_qs, urlsplit

from pdfminer.pdfexceptions import PDFException
from pdfplumber.utils.exceptions import PdfminerException

CSS = """
:root { font: 15px system-ui, sans-serif; color: #182a33; background: #edf2f4; }
* { box-sizing: border-box; }
body { margin: 0; }
header { padding: 18px 24px; background: #193543; color: white; }
header h1 { margin: 0; font-size: 1.35rem; }
nav { display: flex; flex-wrap: wrap; gap: 8px; padding: 14px 24px; background: white; }
nav a { max-width: 100%; overflow-wrap: anywhere; text-decoration: none; border: 1px solid #b4c7cf; border-radius: 5px; padding: 7px 10px; }
nav a small { display: block; margin-top: 3px; color: #415c6b; }
nav a[aria-current] { background: #e4eff4; border-color: #386984; }
a { color: #155877; }
main { padding: 16px 24px; }
.layout { display: grid; grid-template-columns: minmax(0, 1fr) clamp(190px, 16vw, 245px); gap: 12px; align-items: start; }
.layout.with-pdf { grid-template-columns: minmax(0, .95fr) minmax(0, 1.2fr) clamp(190px, 16vw, 245px); }
.pdf, article, .history { background: white; border: 1px solid #cad8de; border-radius: 7px; min-width: 0; }
.pdf { position: sticky; top: 12px; padding: 12px; }
iframe { display: block; width: 100%; height: 74vh; border: 1px solid #c1d0d8; margin-top: 7px; }
article { padding: 16px; }
h2, h3 { margin-top: 0; }
h2 { font-size: 1.25rem; overflow-wrap: anywhere; }
h3 { font-size: 1rem; }
.table { overflow: auto; margin-bottom: 16px; }
table { width: 100%; border-collapse: collapse; font-size: .91rem; }
th, td { text-align: left; vertical-align: top; border-bottom: 1px solid #dce5e9; padding: 7px; }
th { background: #eff5f7; }
td:nth-child(2) { min-width: 7rem; }
.bad, .good, .info { border-radius: 4px; padding: 10px; }
.bad { background: #fff0dd; }
.good { background: #e1f4e7; }
.info { background: #e4eff4; }
.timestamp { color: #415c6b; font-size: .9rem; }
.history { position: sticky; top: 12px; padding: 10px; font-size: .80rem; }
.history h2 { margin: 0 0 7px; font-size: .94rem; }
.history ol { margin: 0; padding: 0; list-style: none; max-height: calc(100vh - 98px); overflow: auto; }
.history li { padding: 5px 7px; margin-bottom: 5px; border-radius: 4px; overflow-wrap: anywhere; line-height: 1.35; }
.history time { display: block; margin-bottom: 2px; color: #415c6b; font-size: .74rem; }
.duplicate { color: #8a2525; background: #fceaea; border: 1px solid #e7b4b4; border-radius: 4px; padding: 10px; }
.secondary { margin-top: 14px; background: #e4eff4; color: #194359; }
form label { display: block; margin: 10px 0; }
button { background: #145b72; color: white; border: 0; border-radius: 5px; padding: 10px 16px; cursor: pointer; font-weight: 600; }
details { margin-bottom: 14px; }
pre { overflow: auto; background: #eff5f7; padding: 10px; }
@media (max-width: 1080px) {
  .layout.with-pdf { grid-template-columns: minmax(0, .85fr) minmax(0, 1.15fr); }
  .history { position: static; grid-column: 1 / -1; }
  .layout:not(.with-pdf) { grid-template-columns: minmax(0, 1fr); }
  .history ol { max-height: 13rem; }
}
@media (max-width: 750px) {
  main { padding: 12px; }
  .layout.with-pdf { grid-template-columns: minmax(0, 1fr); }
  .pdf { position: static; }
  iframe { height: 55vh; }
}
"""

STATUS = {
    "waiting": "Venter til PDF-filen er ferdig kopiert.",
    "queued": "Venter på at forrige analyse skal bli ferdig.",
    "archive_error": "Kunne ikke flytte PDF-en. Kontroller skrivetilgangen og prøv igjen.",
    "analyzing": "Analyserer PDF-en. Status oppdateres automatisk.",
    "preview": "Klar til kontroll. Sammenlign uttrekket med PDF-en før du godkjenner.",
    "review": "Krever gjennomgang. Levering er sperret.",
    "sending": "Sender godkjent rapport og venter på kvittering.",
    "error": "PDF-en kunne ikke analyseres. Kontroller filen og prøv igjen.",
    "delivered": "Godkjent og levert til testmottakeren.",
    "already_delivered": "Mottakeren bekreftet at rapporten allerede er registrert.",
    "rejected": "Testmottakeren avviste rapportdataene.",
    "conflict": "Rapporten har en registrering med annet innhold. Bruk en egen testjournal for en ny skjemaversjon.",
    "broker_unreachable": "Avsenderen fikk ikke kontakt med Mosquitto. Sjekk broker-adressen og MQTT-porten før du prøver igjen.",
    "unconfirmed": "Ingen gyldig kvittering. Sjekk testmottakeren og prøv igjen.",
}


@dataclass
class ReviewJob:
    fingerprint: tuple | None
    revision: str
    document: bytes | None = None
    analysis: Future | None = None
    delivery: Future | None = None
    review: dict | None = None
    updated: str = ""
    waiting_since: float | None = None
    archive: str | None = None
    move_failed: bool = False

    @property
    def status(self):
        if self.delivery:
            return "sending"
        if self.analysis:
            return "analyzing" if self.analysis.running() else "queued"
        if self.waiting_since is not None:
            return "waiting"
        if self.move_failed:
            return "archive_error"
        return self.review["status"] if self.review else "error"


BUSY = {"waiting", "queued", "analyzing", "sending"}
BADGES = {
    "waiting": "Kopieres", "queued": "I kø", "analyzing": "Analyserer",
    "preview": "Klar til kontroll", "review": "Krever gjennomgang",
    "error": "Analysefeil", "sending": "Sender", "delivered": "Levert",
    "already_delivered": "Allerede mottatt", "conflict": "Konflikt ved levering", "rejected": "Avvist",
    "broker_unreachable": "Mosquitto utilgjengelig", "unconfirmed": "Venter på kvittering", "archive_error": "Kunne ikke flytte",
}


HISTORY_LIMIT = 50


class ActivityHistory:
    def __init__(self, path=None):
        self.path = path
        self.entries = deque(maxlen=HISTORY_LIMIT)
        if path is None:
            return
        try:
            with path.open(encoding="utf-8") as stream:
                for line in stream:
                    try:
                        timestamp, style, message = json.loads(line)
                    except (TypeError, ValueError):
                        continue
                    if style in ("good", "duplicate", "bad", "info") and all(
                            isinstance(item, str) for item in (timestamp, message)):
                        self.entries.appendleft((timestamp, style, message))
        except FileNotFoundError:
            pass
        except OSError as error:
            print(f"Kunne ikke lese meldingshistorikken: {error}", flush=True)

    def add(self, style, message):
        entry = (datetime.now().strftime("%d.%m.%Y %H:%M:%S"), style, message)
        self.entries.appendleft(entry)
        if self.path is not None:
            try:
                self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                fd = os.open(self.path, os.O_APPEND | os.O_CREAT | os.O_WRONLY, 0o600)
                with os.fdopen(fd, "a", encoding="utf-8") as stream:
                    stream.write(json.dumps(entry, ensure_ascii=False) + "\n")
            except OSError as error:
                print(f"Kunne ikke lagre meldingshistorikken: {error}", flush=True)

    def outcome(self, filename, status):
        style = "good" if status == "delivered" else "duplicate" if status == "already_delivered" else "bad"
        label = {"already_delivered": "Allerede registrert", "unconfirmed": "Ingen kvittering"}.get(
            status, BADGES[status]
        )
        self.add(style, f"{label} · {filename}")


def move_to_folder(file, destination, document):
    """Flytt originalen uten å overskrive en fil med samme navn."""
    with file.open("rb") as source:
        original = os.fstat(source.fileno())
        if source.read() != document or not os.path.samestat(original, file.lstat()):
            return None
        attempt = 1
        while True:
            name = file.name if attempt == 1 else f"{file.stem}-{attempt}{file.suffix}"
            target = destination / name
            try:
                os.link(file, target, follow_symlinks=False)
            except FileExistsError:
                attempt += 1
                continue
            break
        try:
            current = file.lstat()
            if (not os.path.samestat(original, target.lstat()) or not os.path.samestat(original, current)
                    or (original.st_size, original.st_mtime_ns) != (current.st_size, current.st_mtime_ns)):
                target.unlink()
                return None
            file.unlink()
        except OSError:
            target.unlink(missing_ok=True)
            raise
    return target


def fingerprint(path):
    try:
        info = path.stat()
    except OSError:
        return None
    return info.st_ino, info.st_size, info.st_mtime_ns


def table(headings, rows):
    if not rows:
        return ""
    cells = "".join(f"<th scope='col'>{escape(title)}</th>" for title in headings)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    return f"<div class='table'><table><thead><tr>{cells}</tr></thead><tbody>{body}</tbody></table></div>"


def page_link(index, page):
    if not page:
        return "–"
    return f'<a href="/pdf/{index}#page={int(page)}" target="pdf-view">Side {int(page)}</a>'


def approval(index, review, token, revision):
    if not review["payload"]:
        return ""
    special = ""
    if review["requires_check"]:
        special = (
            '<label class="bad"><input type="checkbox" name="order" value="yes" required> '
            + escape(review["requires_check"]) + "</label>"
        )
    return f'''<form method="post" action="/approve/{index}">
        <input type="hidden" name="token" value="{token}">
        <input type="hidden" name="revision" value="{revision}">
        {special}
        <label><input type="checkbox" name="verified" value="yes" required>
        Jeg har sammenlignet prøver, verdier, enheter og datoer med originalen.</label>
        <button>Godkjenn og send til testmottaker</button>
    </form>'''


def render(index, files, job, token, queue, history):
    name = files[index].name if job else "Ingen PDF-er i køen"
    navigation = "".join(
        f'<a href="/report/{i}" {"aria-current=page" if i == index else ""}>{escape(label)}'
        f'<small>{escape(badge)}</small></a>'
        for i, label, badge in queue
    )
    review = (job.review if job else None) or {
        "draft": None, "payload": None, "sources": [], "normalized": {},
        "sample_sources": {}, "issues": [], "findings": {},
    }
    payload = review["draft"] or {}
    source = {(row["sample"], row.get("field")): row for row in review["sources"]}
    sample_pages = {row["sample"]: row.get("sample_page") for row in review["sources"]}
    fields = payload.get("fields") or list(review["normalized"].values())
    samples = payload.get("samples") or [row["details"] for row in review["sample_sources"].values()]
    sample_rows = [
        (str(row["sample"]), escape(row["label"]), escape(row["material"]), escape(row["note"] or "–"),
         page_link(index, sample_pages.get(row["sample"])
                   or review["sample_sources"].get(row["sample"], {}).get("page")))
        for row in samples
    ]
    result_rows = []
    for row in fields:
        candidate = source.get((row["sample"], row["field"]), {})
        value = "Mangler"
        if row["status"] == "reported":
            operator = "" if row["operator"] == "=" else row["operator"]
            value = f"{operator}{str(row['value']).replace('.', ',')} {row['unit']}"
        result_rows.append((
            str(row["sample"]), escape(row["field"] or "–"), escape(row["period"]), escape(value), escape(row.get("uncertainty") or "–"),
            escape(candidate.get("raw") or "–"), page_link(index, candidate.get("page")),
        ))
    method_rows = [
        (str(row["sample"]), escape(row["field"] or "–"), escape(row.get("method") or "–"),
         {True: "Ja", False: "Nei", None: "Ikke oppgitt"}[row.get("accredited")])
        for row in fields
    ]
    issues = "".join(f"<li>{escape(issue)}</li>" for issue in review["issues"])
    details = "".join(
        f"<li>Kilde {key}: {escape(', '.join(reasons))}</li>" for key, reasons in review["findings"].items()
    )
    warnings = f'<ul class="bad">{issues}{details}</ul>' if issues or details else ""
    status = job.status if job else None
    style = "good" if status in {"preview", "delivered"} else (
        "duplicate" if status == "already_delivered" else "info" if status in BUSY else "bad"
    )
    extraction = ""
    if review.get("extraction_path"):
        issue = f" · {escape(review['model_first_issue'])}" if review.get("model_first_issue") else ""
        extraction = f'<p class="timestamp">{escape(review["extraction_path"])}{issue}</p>'
    timestamp = f'<p class="timestamp">Sist oppdatert {job.updated}</p>' if job and job.updated else ""
    message = STATUS[status] if job else "Legg en PDF i dropBox-mappa. Nye filer vises automatisk."
    warnings = f'<p class="{style if job else "info"}" role="status">{message}</p>{timestamp}{extraction}{warnings}'
    rerun = ""
    if job and status not in BUSY:
        action = "archive" if job.move_failed else "reanalyze"
        button = "Prøv å flytte filen på nytt" if job.move_failed else "Analyser PDF på nytt"
        rerun = f'''<form method="post" action="/{action}/{index}">
          <input type="hidden" name="token" value="{token}">
          <input type="hidden" name="revision" value="{job.revision}">
          <button class="secondary">{button}</button>
        </form>'''
    content = ""
    if job and job.review:
        metadata = payload.get("report_metadata")
        if metadata:
            content = f'''<h3>Rapportopplysninger (testdata)</h3>
        <p>Firma: {escape(metadata["company_name"])}<br>
        Ansvarlig underskrift: {escape(metadata["responsible_signatory"])}<br>
        Fritekst: {escape(metadata["free_text"])}</p>'''
        content += f'''<h3>Prøver</h3>
        {table(("Prøve", "Merking", "Materiale", "Merknad", "Kilde"), sample_rows)}
        <h3>Analyseresultater</h3>
        {table(("Prøve", "Analytt / isotop", "Uttaksdato", "Resultat", "Måleusikkerhet", "Kildetekst", "PDF"), result_rows)}
        <details><summary>Metode og akkreditering</summary>
        {table(("Prøve", "Analytt / isotop", "Metode", "Akkreditert"), method_rows)}</details>'''
        if status not in BUSY and not job.archive:
            content += approval(index, review, token, job.revision)
    pdf = ""
    if job and job.document is not None:
        pdf = f'''<section class="pdf">
          <a href="/pdf/{index}" target="_blank" rel="noopener">Åpne original PDF i egen fane</a>
          <iframe name="pdf-view" src="/pdf/{index}" title="Original PDF"></iframe>
        </section>'''
    activity = "".join(
        f'<li class="{style}"><time>{escape(timestamp)}</time>{escape(message)}</li>'
        for timestamp, style, message in history
    )
    return f'''<!doctype html><html lang="nb"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>Kildekontroll – {escape(name)}</title><style>{CSS}</style></head>
    <body><header><h1>Kildekontroll før levering</h1></header>
    <nav id="queue" aria-label="Rapporter">{navigation}</nav>
    <main class="layout{' with-pdf' if pdf else ''}">{pdf}<article>
      <h2>{escape(name)}</h2>{warnings}{content}{rerun}
      <p id="connection" class="bad" hidden>Gjennomgangen mistet kontakt med avsenderen. Venter på ny kontakt.</p>
    </article>
    <aside class="history" aria-labelledby="history-title">
      <h2 id="history-title">Historikk</h2>
      <p id="history-empty" {'hidden' if history else ''}>Ingen meldinger ennå.</p>
      <ol id="history" aria-live="polite">{activity}</ol>
    </aside></main>
    <script>
      const index = {json.dumps(index)};
      const current = {json.dumps([job.revision, status] if job else None)};
      let queue = {json.dumps([list(item) for item in queue], ensure_ascii=True).replace("<", chr(92) + "u003c")};
      let navigating = false;
      let shownHistory;
      for (const form of document.forms) {{
        form.addEventListener("submit", () => {{ navigating = true; }});
      }}
      async function poll() {{
        try {{
          const response = await fetch(index === null ? "/status" : "/status/" + index, {{cache: "no-store"}});
          if (!response.ok) throw new Error("Status unavailable");
          const next = await response.json();
          document.getElementById("connection").hidden = true;
          if (!navigating && !next.current && (current || next.queue.length)) {{
            location.replace("/");
            return;
          }}
          if (!navigating && JSON.stringify(next.current) !== JSON.stringify(current)) {{
            location.reload();
            return;
          }}
          if (JSON.stringify(queue) !== JSON.stringify(next.queue)) {{
            queue = next.queue;
            const nav = document.getElementById("queue");
            nav.replaceChildren(...queue.map(([id, name, status]) => {{
              const link = document.createElement("a");
              link.href = "/report/" + id;
              if (id === index) link.setAttribute("aria-current", "page");
              link.append(document.createTextNode(name));
              const badge = document.createElement("small");
              badge.textContent = status;
              link.append(badge);
              return link;
            }}));
          }}
          const historyState = JSON.stringify(next.history);
          if (shownHistory !== historyState) {{
            shownHistory = historyState;
            const list = document.getElementById("history");
            list.replaceChildren(...next.history.map(([timestamp, style, message]) => {{
              const item = document.createElement("li");
              item.className = style;
              const time = document.createElement("time");
              time.textContent = timestamp;
              item.append(time, document.createTextNode(message));
              return item;
            }}));
            document.getElementById("history-empty").hidden = next.history.length > 0;
          }}
        }} catch {{
          document.getElementById("connection").hidden = false;
        }}
        if (!navigating) setTimeout(poll, 1000);
      }}
      setTimeout(poll, 1000);
    </script></body></html>'''



def serve(path, port, prepare, save, deliver, watch=False, history_file=None):
    if watch:
        path.mkdir(parents=True, exist_ok=True)
        folders = {name: path / name for name in ("prosessed", "failed")}
        for folder in folders.values():
            folder.mkdir(exist_ok=True)
            if folder.is_symlink() or not folder.is_dir():
                raise SystemExit(f"Velg en lokal mappe for {folder.name}.")
        files = {}
    else:
        pdfs = sorted(file for file in path.glob("*.pdf") if file.is_file()) if path.is_dir() else [path]
        if not pdfs or any(not file.is_file() or file.suffix.lower() != ".pdf" for file in pdfs):
            raise SystemExit("Velg en PDF-fil eller en mappe med PDF-filer.")
        files = dict(enumerate(pdfs))
    token = token_urlsafe(32)
    cache = {}
    worker = ThreadPoolExecutor(max_workers=1)
    next_index = len(files)
    history = ActivityHistory(history_file)
    last_scan = 0

    def record(file, review):
        review["input_file"] = file.name
        save(review)

    def remove(index):
        job = cache.pop(index, None)
        if job and job.analysis:
            job.analysis.cancel()
        files.pop(index, None)

    def refresh_job(index, restart=False):
        file = files[index]
        job = cache.get(index)
        signature = fingerprint(file)
        if job and job.delivery:
            if not job.delivery.done():
                return job
            try:
                job.review["status"] = job.delivery.result()
            except Exception:
                job.review["status"] = "unconfirmed"
            job.delivery = None
            record(file, job.review)
            job.updated = datetime.now().strftime("%H:%M:%S")
            if watch and job.review["status"] in {"delivered", "already_delivered", "conflict", "rejected"}:
                job.archive = "failed" if job.review["status"] in {"conflict", "rejected"} else "prosessed"
            else:
                history.outcome(file.name, job.review["status"])
        if restart or job is None or job.fingerprint != signature:
            if job and job.analysis:
                job.analysis.cancel()
            job = ReviewJob(signature, token_urlsafe(16), waiting_since=monotonic() if watch else None)
            cache[index] = job
        if job.document is None and (job.waiting_since is None or monotonic() - job.waiting_since >= 1):
            job.waiting_since = None
            try:
                job.document = file.read_bytes()
            except OSError:
                return job
            job.analysis = worker.submit(prepare, file)
        if job.analysis and job.analysis.done():
            try:
                document, review = job.analysis.result()
            except (PDFException, PdfminerException, ValueError):
                job.analysis = None
                if watch:
                    job.archive = "failed"
                    record(file, {"status": "error", "issues": ["PDF-en kunne ikke leses"]})
                else:
                    history.outcome(file.name, "error")
            except Exception:
                job.analysis = None
                history.outcome(file.name, "error")
            else:
                if document != job.document or fingerprint(file) != signature:
                    return refresh_job(index, restart=True)
                job.analysis = None
                job.review = review
                job.updated = datetime.now().strftime("%H:%M:%S")
                record(file, review)
                if watch and not review["payload"] and not review.get("retryable"):
                    job.archive = "failed"
                elif not review["payload"]:
                    reason = review.get("model_first_issue") or next(iter(review["issues"]), STATUS["review"])
                    history.add("bad", f"{file.name}: {reason}")
        if job.archive and not job.move_failed:
            try:
                moved = move_to_folder(file, folders[job.archive], job.document)
            except OSError:
                job.move_failed = True
                if job.review and job.review["status"] in {"delivered", "already_delivered", "conflict", "rejected"}:
                    history.outcome(file.name, job.review["status"])
                history.outcome(file.name, "archive_error")
            else:
                if moved is None:
                    return refresh_job(index, restart=True)
                if job.archive == "prosessed":
                    duplicate = job.review["status"] == "already_delivered"
                    style = "duplicate" if duplicate else "good"
                    outcome = "Allerede registrert" if duplicate else "Ny rapport levert"
                    history.add(style, f"{outcome} · {moved.name} → {moved.parent.name}/")
                else:
                    reason = (job.review or {}).get("model_first_issue") or next(iter((job.review or {}).get("issues", [])), None)
                    if not reason:
                        reason = STATUS[job.review["status"]] if job.review else "PDF-en kunne ikke leses."
                    history.add("bad", f"{moved.name} → {moved.parent.name}/. {reason}")
                remove(index)
                return None
        return job

    def scan(force=False):
        nonlocal next_index, last_scan
        now = monotonic()
        if not force and now - last_scan < 0.5:
            return
        last_scan = now
        if watch:
            incoming = {file for file in path.iterdir()
                        if file.suffix.lower() == ".pdf" and not file.is_symlink() and file.is_file()}
            for index, file in list(files.items()):
                job = cache.get(index)
                if file not in incoming and not (job and job.delivery):
                    remove(index)
            for file in sorted(incoming - set(files.values()), key=lambda file: file.name.casefold()):
                files[next_index] = file
                next_index += 1
            for index in list(files):
                refresh_job(index)

    def queue():
        return [(index, files[index].name, BADGES[cache[index].status] if index in cache else "Ikke analysert")
                for index in sorted(files, key=lambda index: files[index].name.casefold())]

    class QueueServer(HTTPServer):
        def service_actions(self):
            scan()

    class ReviewHandler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def reply(self, content_type, body):
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "SAMEORIGIN")
            self.end_headers()
            self.wfile.write(body)

        def route(self):
            parts = urlsplit(self.path).path.strip("/").split("/")
            if parts == [""]:
                return "report", None
            if parts == ["status"]:
                return "status", None
            if len(parts) == 2 and parts[1].isascii() and parts[1].isdigit() and len(parts[1]) < 16:
                return parts[0], int(parts[1])
            return None, None

        def check_host(self):
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                self.send_error(403)
                return False
            return True

        def do_GET(self):
            if not self.check_host():
                return
            route, index = self.route()
            if route not in {"report", "pdf", "status"}:
                return self.send_error(404)
            scan()
            if route == "report" and index not in files:
                index = queue()[0][0] if files else None
                if index is not None and self.path not in {"/", ""}:
                    self.send_response(303)
                    self.send_header("Location", f"/report/{index}")
                    self.end_headers()
                    return
            job = refresh_job(index) if index in files else None
            if route == "status":
                current = [job.revision, job.status] if job else None
                return self.reply("application/json", json.dumps({
                    "current": current, "queue": queue(), "history": list(history.entries),
                }).encode())
            if route == "pdf":
                if not job or job.document is None:
                    return self.send_error(404, "PDF-filen er ikke tilgjengelig")
                return self.reply("application/pdf", job.document)
            if index not in files:
                index = None
            self.reply("text/html; charset=utf-8", render(index, files, job, token, queue(), history.entries).encode())

        def do_POST(self):
            if not self.check_host():
                return
            route, index = self.route()
            if route not in {"approve", "reanalyze", "archive"} or index not in cache:
                return self.send_error(404)
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 4096:
                    raise ValueError
                form = parse_qs(self.rfile.read(size).decode())
            except (ValueError, UnicodeError):
                return self.send_error(400)
            if form.get("token") != [token]:
                return self.send_error(403)
            job = refresh_job(index)
            if not job or form.get("revision") != [job.revision] or job.status in BUSY:
                return self.send_error(409, "Uttrekket er endret eller under behandling. Åpne rapporten på nytt.")
            if route == "archive":
                if not job.move_failed:
                    return self.send_error(409)
                job.move_failed = False
                refresh_job(index)
            elif route == "reanalyze":
                if job.archive:
                    return self.send_error(409)
                refresh_job(index, restart=True)
            else:
                if job.archive:
                    return self.send_error(409)
                if form.get("verified") != ["yes"]:
                    return self.send_error(403)
                review = job.review
                if not review or not review["payload"] or (review["requires_check"] and form.get("order") != ["yes"]):
                    return self.send_error(422)
                try:
                    unchanged = files[index].read_bytes() == job.document
                except OSError:
                    unchanged = False
                if not unchanged:
                    refresh_job(index, restart=True)
                    return self.send_error(409, "PDF-en ble endret. Kontroller det nye uttrekket før levering.")
                job.delivery = worker.submit(deliver, review["payload"])
            self.send_response(303)
            self.send_header("Location", f"/report/{index}")
            self.end_headers()

    with QueueServer(("127.0.0.1", port), ReviewHandler) as server:
        if watch:
            print(f"Overvåker PDF-er i {path.resolve()}", flush=True)
            scan(force=True)
        print(f"Åpne gjennomgangen i nettleseren: http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            worker.shutdown(wait=False, cancel_futures=True)
            for index, job in list(cache.items()):
                if job.delivery and not job.delivery.cancelled():
                    try:
                        job.delivery.result()
                    except Exception:
                        pass
                    refresh_job(index)
