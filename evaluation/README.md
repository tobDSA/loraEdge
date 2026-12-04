# Modellkartlegging og evaluering

MacBook Air med Apple M4, arm64, 16 GB delt minne. Ollama 0.40.6
identifiserte Apple M4 via Metal med 11,8 GiB tilgjengelig for GPU.
Den eksisterende modellen ligger i søsterprosjektet
`../huggingFace/huggingFace01/models`. Alle tre ble kjørt gjennom samme
lokale Ollama-instans med skyfunksjoner av. Tabellen bruker tagg og lokal
Ollama-ID som versjonsidentifikator. Kjøringen brukte 4096 konteksttokener,
temperatur 0 og seed 42.

| Modell | Lokal ID | Format | Størrelse | Rader riktige |
| --- | --- | --- | --- | --- |
| Gemma 3 `gemma3:4b` | `68ceab7e468a` | GGUF Q4_K_M | 3,4 GB | 15/15 |
| Qwen3 `hf.co/Qwen/Qwen3-4B-GGUF:Q4_K_M` | `3c4f22130d40` | GGUF Q4_K_M | 2,5 GB | 15/15 |
| Ministral 3 `ministral-3:8b` | `1922accd5827` | GGUF Q4_K_M | 6,0 GB | 7/15 |

Ollama kan kjøre hver modell som vist i oppstarten, med `--model` og
taggen fra tabellen. Ollamas vanlige modellmappe inneholdt ingen modeller.
Ingen andre nedlastede språkmodeller ble funnet i prosjektet eller den
inspiserte lokale Hugging Face-cachen. Sistnevnte inneholdt en timm
CLIP-modell for bilder.

## Resultater

En rad teller som riktig når rapport-ID, felt, prøvenummer, talltekst,
normalisert verdi, operator, enhet, uttaksdato, side og status samsvarer
med den visuelt kontrollerte fasiten. Tallene inkluderer fire rader med
manglende resultater. Resultatfilen oppgir sammenligning og gjennomgang
per prøve.

- I rapport `2026-21-135/TX54` fikk alle tre modeller riktig 178, 495, 61,
  47 og 41 Bq/kg, med uttaksdato 2026-08-22.
- I rapport `2025-21-134/TX127` traff Gemma og Qwen samtlige ti rader.
  Ministral fikk de tomme radene 2 og 5 riktig. Den utelot enhetstekst
  fra tallteksten på rad 1, 3, 4, 8, 9 og 10, måleusikkerheten på rad
  8 og 9, og teksten «Ikke analysert» på rad 6 og 7. De åtte radene ble
  flagget, og hele rapporten ble stoppet.
- Gemma 3 er standard for piloten. Den delte førsteplassen på
  uttrekkskvalitet og brukte kortere samlet tid enn Qwen i den observerte
  kjøringen. Tiden inkluderer lasting og eventuell venting i Ollama.
  Målingen er derfor en lokal observasjon, uten en kontrollert
  ytelsessammenligning.

Begge fasitrapportene er syntetiske og dekker samme metode. Utvid med
manuelt kontrollerte produksjonsrapporter og flere uavhengige kjøringer
før modellvalget brukes i produksjon. LoRA-fintuning er ikke utført.

## Verifisert testlevering

Gemma 3 leverte rapport `2026-21-135/TX54` med fem verdier.
Omkjøring ga `already_delivered` og mottakeren hadde fortsatt én
registrering. En ny HTTP-forespørsel med samme nøkkel og innhold fikk
200, ugyldig skjema fikk 422, og endret innhold under samme nøkkel fikk 409.

Ministral 3 ble kjørt med testlevering for rapport `2025-21-134/TX127`.
Kjøringen fikk `review`, og antallet registreringer hos mottakeren
forble én.

OCR ble verifisert ved å rasterisere den gyldige PDF-en til en PDF uten
tekstlag. Vision fant alle fem verdiene. Uttrekket ble merket for lokal
kildekontroll før levering.
