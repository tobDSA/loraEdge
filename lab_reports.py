"""Kildebasert uttrekk av laboratorierapporter med interne metoder."""
from datetime import date
import re

REFERENCE = re.compile(r"\bPrøve\s*(?:nr\.?|ID)\s*:?\s*(P[0-9]+)\b", re.I)
SECTION_METHOD = re.compile(r"Intern\s+metode", re.I)
SECTION_RESULT = re.compile(
    r"(?:^|\|)[ \t]*([^|\n]+?)(?:[ \t]*\|[ \t]*(?:[0-9]+[ \t]+)?|[ \t]+)(Intern\s+metode)\s*[| ]*"
    r"([<>]?\s*(?:[-−]?[0-9]+(?:[,.][0-9]+)?|Ikke analysert))\s*[| ]*"
    r"((?:[kmg]?Bq)(?:[ \t]+[^|/\n]+?(?=[ \t]*/))?"
    r"(?:[ \t]*/[ \t]*(?:kg|g|l|m[²³23]))?(?:[ \t]+vv)?)"
    r"(?:[ |]+((?:±[ \t]*)?[0-9]+(?:[,.][0-9]+)?))?", re.I | re.M,
)
UNIT_REFERENCE = re.compile(r"^([kmg]?Bq)\s+([^/]+?)(\s*/.*)$", re.I)

def clean(cell):
    return " ".join((cell or "").split())


def compact(cell):
    return re.sub(r"\s+", "", cell or "")


# Lesbar ordform når PDF-generatoren deler et ord i en smal kolonne.
MATERIALS = {
    compact(name).casefold(): name for name in (
        "Melk og melkeprodukter", "Geitemelk", "Mild Gulkremle", "Rødbelte slørsopp",
        "Blåbær", "Fiolett svovelriske", "Jordprøver", "Rimsopp", "Mørk brun slørsopp",
        "Krekling", "Gulrød kremle", "Pluggsopp", "Multer", "Kantarell",
    )
}


def material(cell):
    return MATERIALS.get(compact(cell).casefold(), clean(cell))


def field_name(analyte):
    return clean(analyte).removesuffix("?").rstrip()


def reading(number, period, analyte, method, raw, unit, uncertainty, normalize):
    name = field_name(analyte)
    if not name:
        raise ValueError("analyttnavnet mangler")
    unit = clean(unit)
    qualified = UNIT_REFERENCE.fullmatch(unit)
    if qualified:
        # Enkelte laboratorier gjentar isotopen i enhetskolonnen.
        label = re.sub(r"[\W_]", "", name.casefold())
        qualifier = re.sub(r"[\W_]", "", qualified[2].casefold())
        mass = re.search(r"[0-9]+", label)
        reference_mass = re.search(r"[0-9]+", qualifier)
        element = re.sub(r"[0-9]", "", label)
        symbol = re.sub(r"[0-9]", "", qualifier)
        compatible_symbol = 0 < len(symbol) <= 2 and re.fullmatch(
            ".*".join(map(re.escape, symbol)) + ".*", element
        )
        if label != qualifier and not (mass and reference_mass and mass[0] == reference_mass[0]
                                       and compatible_symbol):
            raise ValueError("isotop i enhetskolonnen stemmer ikke med analyttnavnet")
        unit = qualified[1] + qualified[3]
    result = clean(raw)
    return {
        "sample": number, "period": period, "field": name,
        "method": clean(method), "uncertainty": clean(uncertainty) or None,
        "accredited": False if "?" in analyte else None,
        **normalize(f"{result} {unit}".strip() if result.casefold() not in {"", "ikke analysert"} else result),
    }


def sections(pages, report_id, normalize):
    sources, results, samples, issues = [], [], [], []
    heading = re.compile(rf"(?m)^({re.escape(report_id)}-([0-9]+))\s*$")
    for page in pages:
        text = page["text"]
        matches = list(heading.finditer(text))
        tables = [t for t in page["tables"] if compact(t[0][0]).lower() in {"merking", "prøvetaking"}]
        if len(matches) != len(tables):
            issues.append(f"Side {page['page']}: kan ikke koble prøveoverskrifter og prøvetabeller")
            continue
        for index, match in enumerate(matches):
            end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
            section = text[match.end():end]
            values = list(SECTION_RESULT.finditer(section))
            table = tables[index]
            number = int(match[2])
            if len(table) != 2 or not values or len(values) != len(SECTION_METHOD.findall(section)):
                issues.append(f"Prøve {match[1]}: kan ikke lese alle analyserader")
                continue
            headers = [compact(cell).lower() for cell in table[0]]
            row = dict(zip(headers, table[1]))
            sample_type = material(row.get("prøvetype"))
            period = clean(row.get("prøvetaking"))[:10]
            label = row.get("merking")
            label = re.sub(r"Syntetis\s+k", "Syntetisk", clean(label)) if label else match[1]
            samples.append({"sample": number, "label": label, "material": sample_type, "note": None})
            for value in values:
                analyte, method, raw, unit, uncertainty = value.groups()
                footnote = re.fullmatch(r"(.*\?)\s+([0-9]+)", analyte)
                if footnote:
                    analyte, method = footnote[1], f"{footnote[2]} {method}"
                sources.append({"sample": number, "field": field_name(analyte), "page": page["page"],
                                "sample_page": page["page"], "raw": value[0].strip(), "sample_cells": table[1]})
                try:
                    date.fromisoformat(period)
                    results.append(reading(number, period, analyte, method, raw, unit, uncertainty, normalize))
                except ValueError as error:
                    issues.append(f"Prøve {match[1]}: {error}")
    return samples, results, sources, issues


def series(pages, report_id, normalize):
    samples, values, results, sources, issues = [], [], [], [], []
    for page in pages:
        for table in page["tables"]:
            headers = [compact(cell).lower().rstrip(".") for cell in table[0]]
            if "prøvenr" in headers and "prøvetype" in headers and "prøvetaking" in headers:
                for row in table[1:]:
                    cells = dict(zip(headers, row))
                    identifier = compact(cells["prøvenr"])
                    if not identifier:
                        continue  # radfortsettelse fra forrige side
                    match = re.fullmatch(rf"{re.escape(report_id)}-([0-9]+)", identifier)
                    if not match:
                        issues.append(f"Side {page['page']}: ukjent prøvenummer")
                        continue
                    sample = {"sample": int(match[1]), "label": identifier,
                              "material": material(cells["prøvetype"]), "note": None}
                    samples.append((sample, compact(cells["prøvetaking"]), page["page"], row))
            if headers[:4] == ["parameter", "metode", "resultat", "enhet"]:
                values.extend((page["page"], row) for row in table[1:])
    if len(values) != len(samples) or [s[0]["sample"] for s in samples] != list(range(1, len(samples) + 1)):
        return [s[0] for s in samples], [], [], issues + ["Kan ikke avstemme rekkefølgen i prøvetabell og resultattabell"]
    for (sample, period, sample_page, cells), (page, row) in zip(samples, values):
        number = sample["sample"]
        analyte, method, raw, unit, *extra = row
        uncertainty = extra[0] if extra else None
        commentary = field_name(analyte).lower() == "kommentar"
        sources.append({"sample": number, "field": None if commentary else field_name(analyte),
                        "page": page, "sample_page": sample_page,
                        "raw": " | ".join(clean(cell) for cell in row), "sample_cells": cells})
        try:
            date.fromisoformat(period)
            if commentary:
                if sample["material"] != "Jordprøver":
                    raise ValueError("kommentarraden har ingen tilsvarende jordprøve")
                results.append({"sample": number, "period": period, "field": None, **normalize("")})
            else:
                results.append(reading(number, period, analyte, method, raw, unit, uncertainty, normalize))
        except ValueError as error:
            issues.append(f"Prøve {number}: {error}")
    return [s[0] for s in samples], results, sources, issues


def extract(pages, normalize):
    references = {match[1] for page in pages for match in REFERENCE.finditer(page["text"])}
    if len(references) != 1:
        return None
    report_id = references.pop()
    has_sections = any(re.search(rf"(?m)^{re.escape(report_id)}-[0-9]+\s*$", p["text"]) for p in pages)
    parser = sections if has_sections else series
    samples, fields, sources, issues = parser(pages, report_id, normalize)
    numbers = [s["sample"] for s in samples]
    pairs = {(f["sample"], (f["field"] or "").casefold()) for f in fields}
    if (not samples or len(set(numbers)) != len(numbers)
            or set(numbers) != {number for number, _ in pairs} or len(pairs) != len(fields)):
        issues.append("Prøver og analyseresultater kan ikke kobles entydig")
    payload = {
        "schema_version": 4, "report_type": "INTERN_LAB", "report_id": report_id,
        "samples": samples, "fields": fields,
    }
    check = None if has_sections else (
        "Resultattabellen mangler prøvenummer. Kontroller at radrekkefølgen matcher "
        "prøvelisten og at eventuelle jordprøvekommentarer står på riktig plass."
    )
    return payload, sources, issues, check
