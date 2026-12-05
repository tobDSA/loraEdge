"""La en lokal språkmodell finne felter før de verifiseres mot originalen."""
from datetime import datetime
from io import BytesIO
import json
import re

import pdfplumber

MAX_INPUT_CHARS = 12_000
DATE_PATTERN = re.compile(r"\b(?:\d{2}\.\d{2}\.\d{4}|\d{4}[-−–]\d{2}[-−–]\d{2})\b")
MEASUREMENT_PATTERN = re.compile(r"\d+\s*(?:±\s*\d+\s*)?[kmg]?Bq", re.I)
UNIT_PATTERN = re.compile(r"\b(?:[kmg]?Bq)(?=\b|/)", re.I)
DASHES = str.maketrans("−–‐‑", "----")


def object_schema(**properties):
    return {"type": "object", "properties": properties, "required": list(properties),
            "additionalProperties": False}


STRING = {"type": "string"}
NUMBER = {"type": "integer", "minimum": 1}
OPTIONAL_TEXT = {"type": ["string", "null"]}
SCHEMA = object_schema(
    report_id=STRING,
    report_source=NUMBER,
    samples={"type": "array", "minItems": 1, "items": object_schema(
        sample=NUMBER, source=NUMBER, label=STRING, material=STRING, note=OPTIONAL_TEXT,
        date=STRING, date_source=NUMBER,
    )},
    results={"type": "array", "minItems": 1, "items": object_schema(
        sample=NUMBER, source=NUMBER, analyte=STRING, raw=STRING,
        unit=OPTIONAL_TEXT, method=OPTIONAL_TEXT,
    )},
)


def canonical(text):
    return " ".join(text.translate(DASHES).split()).casefold()


def evidence(document):
    """Nummerer dokumentets tekstlinjer og hent eventuelle tabeller."""
    pages, sources = [], {}
    with pdfplumber.open(BytesIO(document)) as pdf:
        for page in pdf.pages:
            text = page.extract_text(x_tolerance=1) or ""
            tables = page.extract_tables()
            pages.append({"page": page.page_number, "text": text, "tables": tables})
            for line in text.splitlines():
                if line.strip():
                    sources[len(sources) + 1] = {"page": page.page_number, "raw": line}
    return pages, sources


def request_model(model, sources, pages, chat, instructions):
    document = json.dumps(
        {"lines": [[index, row["page"], row["raw"]] for index, row in sources.items()],
         "tables": [{"page": page["page"], "rows": table}
                    for page in pages for table in page["tables"]]},
        ensure_ascii=False, separators=(",", ":"),
    )
    if not sources or len(document) > MAX_INPUT_CHARS:
        raise ValueError("Dokumentet mangler lesbar tekst eller er for stort for ett modellkall.")
    response = chat({
        "model": model, "stream": False, "think": False, "keep_alive": 0,
        "options": {"temperature": 0, "seed": 42, "num_ctx": 8192, "num_predict": 3600},
        "format": SCHEMA,
        "messages": [
            {"role": "system", "content": instructions},
            {"role": "user", "content": document},
        ],
    })
    return json.loads(response["message"]["content"])


def linked_to_sample(source, sample, sources, report_id):
    row = sources[source]
    line = canonical(row["raw"])
    if re.match(rf"^0*{sample}(?:\b|[.,])", line):
        return True
    heading = re.compile(rf"^{re.escape(canonical(report_id))}-([0-9]+)\b")
    for earlier in range(source, 0, -1):
        candidate = sources[earlier]
        if candidate["page"] != row["page"]:
            break
        match = heading.match(canonical(candidate["raw"]))
        if match:
            return int(match[1]) == sample
    return False


def contains(needle, sentence):
    token = canonical(needle)
    return bool(token and re.search(rf"(?<!\w){re.escape(token)}(?!\w)", canonical(sentence)))


def verified_payload(suggestion, sources, normalize):
    def source_text(number):
        if number not in sources:
            raise ValueError("Modellen oppga en kildelinje som ikke finnes.")
        return sources[number]["raw"]

    def confirmed_line(number, matches, issue):
        if number in sources and matches(number):
            return number
        # Rett bare en feil linjehenvisning når innholdet peker på én entydig linje.
        candidates = [index for index in sources if matches(index)]
        if len(candidates) == 1:
            return candidates[0]
        raise ValueError(issue)

    report_id = suggestion["report_id"].translate(DASHES).strip()
    confirmed_line(suggestion["report_source"], lambda index: contains(report_id, source_text(index)),
                   "Rapportreferansen kan ikke knyttes entydig til en kildelinje.")

    has_me05 = any("me05_195" in canonical(row["raw"]) for row in sources.values())

    samples, sample_sources, periods = {}, {}, {}
    for entry in suggestion["samples"]:
        number = entry["sample"]
        if number in samples:
            raise ValueError(f"Prøve {number} er duplisert.")

        def sample_matches(index):
            text = source_text(index)
            return (linked_to_sample(index, number, sources, report_id)
                    and all(contains(entry[key], text) for key in ("label", "material"))
                    and (not entry["note"] or contains(entry["note"], text)))

        def date_matches(index):
            text = source_text(index)
            return (contains(entry["date"], text)
                    and ("uttaksdato" in canonical(text)
                         or linked_to_sample(index, number, sources, report_id)))

        source = confirmed_line(entry["source"], sample_matches,
                                f"Merking eller materiale for prøve {number} mangler entydig kilde.")
        if not DATE_PATTERN.fullmatch(entry["date"]):
            raise ValueError(f"Uttaksdatoen for prøve {number} har ukjent format.")
        confirmed_line(entry["date_source"], date_matches,
                       f"Uttaksdatoen for prøve {number} kan ikke bekreftes.")
        date = entry["date"].translate(DASHES)
        periods[number] = datetime.strptime(date, "%d.%m.%Y" if "." in date else "%Y-%m-%d").date().isoformat()
        samples[number] = {key: entry[key] for key in ("sample", "label", "material", "note")}
        sample_sources[number] = {"details": samples[number], **sources[source]}

    fields, verified, seen = [], [], set()
    used_lines = set()
    for entry in suggestion["results"]:
        number, source, analyte = entry["sample"], entry["source"], entry["analyte"].strip()
        text = source_text(source)
        key = (number, canonical(analyte))
        if (number not in samples or key in seen or source in used_lines
                or not linked_to_sample(source, number, sources, report_id)
                or not contains(analyte, text)):
            raise ValueError(f"Resultatet for prøve {number} kan ikke knyttes entydig til oppgitt kilde.")
        seen.add(key)
        used_lines.add(source)
        raw, unit = entry["raw"].strip(), entry["unit"]
        if raw and not contains(raw, text):
            raise ValueError(f"Tallteksten for prøve {number} stemmer ikke med PDF-en.")
        if unit and not contains(unit, text):
            raise ValueError(f"Enheten for prøve {number} stemmer ikke med PDF-en.")
        if not raw and UNIT_PATTERN.search(text):
            raise ValueError(f"Prøve {number} er merket som tom selv om kilden har måleenhet.")
        # Krev hele resultatet som én sammenhengende kildesekvens, også for '<' og '>'.
        if unit:
            expected = canonical(f"{raw} {unit}")
            span = re.search(rf"(?<!\w)(?:[<>−+±-]\s*)?{re.escape(expected)}(?!\w)", canonical(text))
            if not span or span[0] != expected:
                raise ValueError(f"Talltekst, målegrense og enhet for prøve {number} må stå samlet i kilden.")
        value = normalize(f"{raw} {unit}" if unit else raw)
        if entry["method"] and not contains(entry["method"], text):
            raise ValueError(f"Metoden for prøve {number} finnes ikke på resultatraden.")
        field = {"field": analyte, "sample": number, "period": periods[number], **value}
        if entry["method"]:
            field["method"] = entry["method"]
        uncertainty = re.search(r"±\s*[0-9]+(?:[.,][0-9]+)?", text)
        if uncertainty:
            field["uncertainty"] = uncertainty[0]
        fields.append(field)
        verified.append({"source": source, "sample": number, "field": analyte, **sources[source]})

    if set(samples) != {field["sample"] for field in fields}:
        raise ValueError("Uttrekket mangler resultatrader for minst én oppgitt prøve.")
    measurement_lines = {index: len(MEASUREMENT_PATTERN.findall(row["raw"]))
                         for index, row in sources.items() if UNIT_PATTERN.search(row["raw"])}
    if any(count > 1 for count in measurement_lines.values()):
        raise ValueError("Flere aktivitetsverdier på samme kildelinje må avklares i regelsporet.")
    if {index for index, count in measurement_lines.items() if count} - used_lines:
        raise ValueError("Minst én linje med et mulig måleresultat mangler i modellens uttrekk.")
    payload = {"schema_version": 4, "report_type": "ME05_195" if has_me05 else "INTERN_LAB", "report_id": report_id,
               "samples": list(samples.values()), "fields": fields}
    return payload, verified, sample_sources


def prepare(document, model, chat, validate_schema, normalize, instructions):
    pages, sources = evidence(document)
    suggestion = None
    issue = None
    try:
        suggestion = request_model(model, sources, pages, chat, instructions)
        if errors := validate_schema(SCHEMA, suggestion):
            raise ValueError("Modellsvaret følger ikke skjemaet: " + ", ".join(errors))
        payload, verified, samples = verified_payload(suggestion, sources, normalize)
    except (ValueError, TypeError, KeyError) as error:
        issue = str(error)
    if issue is not None:
        return None, issue, suggestion
    return {
        "payload": payload, "draft": payload, "model": model, "status": "preview",
        "requires_check": "Jeg har kontrollert at alle relevante prøver og analysetall i PDF-en er med.",
        "retryable": False, "issues": [], "findings": {}, "sources": verified,
        "sample_sources": samples, "pages": pages, "model_result": suggestion, "normalized": {},
        "extraction_path": "Modell-først",
    }, None, suggestion
