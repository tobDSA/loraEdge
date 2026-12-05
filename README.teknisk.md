# loraEdge – teknisk README

[Brukerforklaring og vanlig oppstart](README.md)

Piloten bruker to lokale prosesser. Avsenderen analyserer og viser PDF-en
for godkjenning. Testmottakeren tar imot godkjente data og lagrer dem i
SQLite. Den vanlige testen bruker HTTP på numerisk loopback, uten proxy
eller omdirigering. Det finnes også et separat MQTT-testløp over
Tailscale. Integrasjon med PostgreSQL ligger utenfor disse testløpene.

## Lokalt oppsett

Krever Python 3.12+, Ollama og macOS med Swift og Vision for OCR.

```sh
python3.12 -m venv venv
venv/bin/python -m pip install -r requirements.txt

# Egen terminal. Bruk den eksisterende modellmappen på denne maskinen.
OLLAMA_HOST=127.0.0.1:11434 OLLAMA_NO_CLOUD=1 OLLAMA_NOPRUNE=1 \
  OLLAMA_MODELS="$PWD/../huggingFace/huggingFace01/models" ollama serve
```

Kommandoene for vanlig bruk står i [Oppstart](README.md#oppstart).
`venv/bin/python loraedge.py review dropBox/syntetic` åpner testfilene på
stedet. Analysen starter når filen velges, og originalen flyttes ikke.
`run PDF` lager en lokal forhåndsvisning.

## Ollama og brannmurgrensen

Ollama kjører på PDF-avsenderen. Modellene ligger allerede på disk i
`OLLAMA_MODELS`. Selve rapportbehandlingen bruker de lokale modellfilene.

| Kontroll | Hvordan piloten er satt opp |
| --- | --- |
| Lokal modelladresse | `OLLAMA_HOST=127.0.0.1:11434` binder Ollama til avsenderen. loraEdge bruker samme adresse som standard. |
| Skyfunksjoner | `OLLAMA_NO_CLOUD=1` slår av Ollamas skymodeller og nettsøk. |
| Modellforespørsler | loraEdges HTTP-klient tillater numerisk loopback og bruker verken proxy eller omdirigering. |
| Originaler og arbeidsdata | PDF, sidetekst, modellinput, rått modellsvar og kjøringsfiler forblir på avsenderen. Brukerskjermen lytter også på loopback. |
| Levering | Etter validering og eksplisitt godkjenning sendes kun JSON med rapportdata. Kvitteringen styrer arkivering av originalen. |

Eksemplet under [Lokalt oppsett](#lokalt-oppsett) starter Ollama med disse
innstillingene. Sjekk i oppstartsloggen at det står
`Ollama cloud disabled: true` og at tjenesten lytter på
`127.0.0.1:11434`. Kjør `ollama list` for å se at den svarer og finner
de nedlastede modellene. [Ollamas dokumentasjon om lokal modus](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features)

### Nettverksgrensen i drift

For planlagt produksjon settes brannmuren opp til å tillate
rapportlevering fra avsenderen til avtalt REST-endepunkt over HTTPS,
med kvittering i retur. Ollama og kontrollskjermen er lokale tjenester
på avsenderen. Brannmurreglene må settes opp og kontrolleres i
driftsmiljøet, i tillegg til programinnstillingene som beskrives her.

Den eksisterende HTTP-testen har mottaker på loopback. Alternativet
[MQTT over Tailscale](#mqtt-over-tailscale) sender godkjente rapportdata
og kvitteringer over tailnettet. Der brukes tilgang til Mosquitto og
topic-rettigheter for å avgrense hvem som kan sende og motta.

## Modulskisse

![UML-lignende komponentdiagram for lokal PDF-behandling og godkjent levering](docs/modulskisse.svg)

[Åpne modulskissen i full størrelse](docs/modulskisse.svg)

Avsenderen og den lokale modellkjøringen ligger innenfor brannmurgrensen.
Planlagt produksjonslevering krysser grensen via et REST API over HTTPS.
Ingest-laget mottar godkjent JSON og registrerer den i PostgreSQL før
dbt-arbeidet.
dbt bruker dataene i PostgreSQL til to formål. **KVALITET** dekker
kontroller av rapportdataene. **TILRETTELEGGING** dekker modellering av
data for videre bruk. Den lokale piloten kjører `receiver_v2` og SQLite.

| Modul | Oppgave |
| --- | --- |
| [loraedge.py](loraedge.py) | Leser PDF-en med pdfplumber, håndterer OCR ved behov, velger uttrekksmetode og validerer tall og kildehenvisninger før levering. Inneholder også testmottakeren. |
| [vision_ocr.swift](vision_ocr.swift) | Bruker macOS Vision til å lese tekst i rasteriserte sider lokalt. OCR-uttrekk som krever kildekontroll, sperres for levering i piloten. |
| [lab_reports.py](lab_reports.py) | Leser rapporter med intern metode ved hjelp av prøveoverskrifter, tabellkolonner og radrekkefølge. Den samlede serien må få en særskilt bekreftelse på radkoblingen. |
| [sender_review.py](sender_review.py) | Viser PDF, prøver, analyseresultater og kildesider på avsenderen. Ved godkjenning sendes payloaden som allerede er kontrollert, uten ny modellkjøring. |
| [evaluate.py](evaluate.py) | Sammenligner hver lokal språkmodell mot samme fasit for de to rapportene om radioaktivitet i fôr og næringsmidler. Evalueringen kjører adskilt fra levering. |

### Språkmodellens rolle

For rapportoppsettet med metodekode `ME05_195` får Ollama
[faginstruksen](report_specs/me05_195.v2.md) og et uttrekk Python allerede
har delt inn i rapportreferanse, uttaksdato og resultatrader. Hver rad
har kilde-ID, side, prøvenummer, analyttnavn og original talltekst.
Modellen kopierer kildefeltene, foreslår enhet og resultatstatus, og
returnerer dem etter [modellskjemaet](report_specs/model.v2.json).
Python validerer og normaliserer tallene. Gemma 3 er standard. Qwen3 og
Ministral 3 kan velges for sammenligning med `--model`.

`lab_reports.py` pakker rapporter med intern metode ved hjelp av
prøveoverskrifter og tabellregler. I denne grenen blir Ollama ikke kalt.
Reglene er felles for flere rapporter, men formatgjenkjenningen er
tilpasset oppsettene vi har testet.

Original-PDF, sidetekst og modellforespørsler behandles lokalt på
avsenderen. Mottakeren får den godkjente payloaden etter
[det felles testskjemaet](report_specs/test-payload.v4.json).

## Lagring og duplikater

`LORAEDGE_STATE` styrer hvor hver prosess lagrer data. Standardmappa er
`.loraedge/`. Brukerkommandoene bruker `.loraedge/gjennomgang-v4/`.

| Fil eller mappe | Innhold |
| --- | --- |
| `received.sqlite` | Mottakerens SQLite-database. Tabellen `reports` har idempotensnøkkelen som primærnøkkel og lagrer den mottatte, strukturerte JSON-en. |
| `delivery.sqlite` | Avsenderens leveringsjournal. Den lagrer nøkkel, SHA-256 av JSON-payloaden og leveringsstatus. |
| `run-*.json` | Lokale kjøringsfiler med blant annet originalceller, sidetall, modellresultat og status. |
| `dropBox/prosessed/` | Original-PDF-er som avsenderen har flyttet etter kvittering. |

Avsenderen beregner idempotensnøkkelen som SHA-256 av en JSON-liste med
mottakeradresse, rapporttype og rapportreferanse. For laboratorierapporter
med intern metode beholdes rapporttypeverdien fra den eldre kontrakten
ved beregning av nøkkelen, slik at rapporten får samme nøkkel ved overgang
til v4. Filnavnet inngår ikke.

| Tilstand i mottaket | HTTP-svar | Resultat |
| --- | --- | --- |
| Nøkkelen er ny | `201`, `already_registered: false` | JSON lagres. |
| Samme nøkkel og identisk innhold | `200`, `already_registered: true` | Eksisterende rad beholdes. Brukeren får «Allerede registrert». |
| Samme nøkkel og annet innhold | `409` | Konflikt. Avsenderen oppdager også endret innhold dersom nøkkelen allerede er i dens journal. |

Kun en kvittering med samme nøkkel gir bekreftet levering og flytting til
`prosessed/`. Hvis kvitteringen mangler, blir PDF-en i køen. Omstart
bevarer duplikathistorikken så lenge den samme databasen brukes.
Ny tilstandsmappe gir en ny database og egen historikk.

## Rapportoppsett

Laboratorierapporter med syntetiske rapport-ID-er som `DEMO0002` kan
ha prøveopplysninger i spalter i stedet for en innrammet prøvetabell.
Uttrekket bruker kolonneposisjonene og den eksplisitte prøveoverskriften
til å koble prøvedato og materiale med analysetabellen i samme avsnitt.
Dette oppsettet krever ikke metodekoden for rapportene om radioaktivitet
i fôr og næringsmidler.


`ME05_195` er metodekoden som står i to av prøvesvarene om radioaktivitet i
fôr og næringsmidler. Programmet bruker koden til å kjenne igjen
rapportoppsettet og velge riktig faginstruks.

| Filnavn | Oppsett og grunnlag for uttrekk |
| --- | --- |
| [708878_syntetisk_layout.pdf](dropBox/syntetic/708878_syntetisk_layout.pdf)<br>[VI_PS_2026_21_135_syntetisk_layout.pdf](dropBox/syntetic/VI_PS_2026_21_135_syntetisk_layout.pdf) | **Radioaktivitet i fôr og næringsmidler.** Tabellene leses fra kolonneplasseringen og kobles på prøvenummer. Ollama foreslår analytt og resultat for hver rad, og koden sjekker kilden. |
| [Rapport_P2609482_1_syntetisk_layout.pdf](dropBox/syntetic/Rapport_P2609482_1_syntetisk_layout.pdf)<br>[Rapport_P261107_1_syntetisk_layout.pdf](dropBox/syntetic/Rapport_P261107_1_syntetisk_layout.pdf) | **Intern metode med avsnitt per prøve.** Prøve-ID i avsnittsoverskriften avgrenser prøvetabell og resultat. |
| [Rapport_P2610835_1_syntetisk_layout.pdf](dropBox/syntetic/Rapport_P2610835_1_syntetisk_layout.pdf) | **Intern metode med prøveavsnitt over flere sider.** Prøve-ID står ved hver analysetabell. Jordprøvekommentarer bevares i kilden. |

Alle oppsettene bruker `report_specs/test-payload.v4.json`. Analyttnavnet beholdes fra kilden. Resultater og
prøver har samme struktur på tvers av oppsettene. Måleusikkerhet fra kilden
beholdes som tekst uten å anta en enhet. Ved OCR eller uavklarte
prøvekoblinger stoppes levering, med unntak av den dokumenterte og
særskilt godkjente radrekkefølgen for den samlede serien.

| Variabel | Standard eller bruk |
| --- | --- |
| `LORAEDGE_MODEL` | Overstyr modellvalget. Kan også settes med `--model`. |
| `LORAEDGE_OLLAMA` | `http://127.0.0.1:11434` |
| `LORAEDGE_TEST_URL` | `http://127.0.0.1:8765/reports` |
| `LORAEDGE_TEST_TOKEN` | Valgfri Bearer-verdi. Sett samme verdi i begge prosessene. |
| `LORAEDGE_STATE` | `.loraedge` |

Sider med lite tekst og sider med metodekode uten lesbar resultattabell
OCR-leses lokalt med Vision. OCR-sider krever lokal kildekontroll, blant
annet fordi OCR kan feiltolke målegrenser eller flytte verdier mellom
kolonner. Prøvenumre avstemmes mot antall mottatte prøver. Resultatene
leveres samlet etter validering av hele rapporten.

## MQTT over Tailscale

| Maskin | Rolle |
| --- | --- |
| `tibstud14.taile118ca.ts.net` | Avsender. Kjører lokal PDF-analyse, Ollama og nettlesergjennomgangen. |
| `tibstud16.taile118ca.ts.net` | Mottak. Kjører Mosquitto på port 1883 og `receiver-mqtt`, som lagrer i SQLite. |

På begge maskiner, fra prosjektmappa, oppdater miljøet med
`venv/bin/python -m pip install -r requirements.txt`. Sett
`LORAEDGE_MQTT_USERNAME` og `LORAEDGE_MQTT_PASSWORD` i hver terminal
dersom brokeren bruker passord. Bruk avsenderkontoen på tibstud14 og
mottakerkontoen på tibstud16.

**På tibstud16**, med Mosquitto i gang:

```sh
LORAEDGE_STATE=.loraedge/tailscale-v4 venv/bin/python loraedge.py receiver-mqtt
```

Denne kommandoen kobler mottakeren til Mosquitto på `127.0.0.1:1883`.
Vent på meldingen «MQTT-mottaker lytter».

**På tibstud14**:

```sh
nc -vz tibstud16.taile118ca.ts.net 1883
LORAEDGE_STATE=.loraedge/tailscale-v4 venv/bin/python loraedge.py review-mqtt
```

Åpne [gjennomgangen](http://127.0.0.1:8766/) i nettleseren på tibstud14.
Hvis den lokale HTTP-gjennomgangen allerede kjører på samme port, stopp
den først eller start `review-mqtt --port 8767` og åpne den porten.
Godkjenn en syntetisk rapport som vanlig. Bruk samme tilstandsmappe ved
omkjøring på hver maskin. Databasene ligger lokalt på hver sin maskin.

### Mosquitto på tibstud16

Hvis `nc` melder «Connection refused», vises **Mosquitto utilgjengelig**
i avsenderens kø. Sjekk på tibstud16 om Mosquitto kjører og hvilken
adresse den lytter på. På Ubuntu kan du bruke:

```sh
systemctl status mosquitto --no-pager
ss -ltn 'sport = :1883'
```

Kontroller at Mosquitto lytter på Tailscale-adressen og at tilgangen
er tillatt fra tibstud14 i tailnettet.
En Mosquitto-instans som kjører på tibstud14, tar ikke imot på tibstud16.

For et eget testoppsett uten en eksisterende brokerkonfigurasjon kan
Mosquitto bruke to lyttere, én for den lokale mottakeren og én på
Tailscale-IP-en. Eksemplet bruker egne kontoer med avgrensede
topic-rettigheter. Opprett passordfila bare første gang.

```sh
mkdir -p .loraedge/mqtt
mosquitto_passwd -c .loraedge/mqtt/passwd loraedge-sender
mosquitto_passwd .loraedge/mqtt/passwd loraedge-receiver
cat > .loraedge/mqtt/acl <<'EOF'
user loraedge-sender
topic write loraedge/v4/reports
topic read loraedge/v4/acks/+

user loraedge-receiver
topic read loraedge/v4/reports
topic write loraedge/v4/acks/+
EOF
tail_ip=$(tailscale ip -4)
test -n "$tail_ip" && cat > .loraedge/mqtt/mosquitto.conf <<EOF
listener 1883 127.0.0.1
listener 1883 $tail_ip
allow_anonymous false
password_file $PWD/.loraedge/mqtt/passwd
acl_file $PWD/.loraedge/mqtt/acl
EOF
test -n "$tail_ip" && mosquitto -c .loraedge/mqtt/mosquitto.conf
```

Bruk `--broker` eller `LORAEDGE_MQTT_HOST` for å overstyre broker-adressen,
og `--mqtt-port` eller `LORAEDGE_MQTT_PORT` for porten. Fjernforbindelser
bruker et Tailscale-navn under `.ts.net` som må slå opp til en
Tailscale-adresse. MQTT går over den krypterte Tailscale-forbindelsen
mellom maskinene. Den lokale forbindelsen til brokeren bruker loopback.
[Konfigurasjon for Mosquitto](https://mosquitto.org/man/mosquitto-conf-5.html)

### Emner og kvitteringer

Avsenderen publiserer godkjent rapport-JSON på `loraedge/v4/reports`
med QoS 1. Mottakeren validerer og lagrer i SQLite før den kvitterer på
`loraedge/v4/acks/<kvitterings-id>`. Kvitteringen må inneholde samme
idempotensnøkkel, kontrollsum og kvitterings-ID. Bekreftelsen fra
Mosquitto alene flytter ikke PDF-en til `prosessed/`. Uten kvittering fra
rapportmottakeren blir PDF-en liggende i køen. Ved en gjentatt levering
kvitterer mottakeren for den eksisterende SQLite-raden. Meldinger
publiseres uten retain.

## Før produksjonsbruk

Bekreft felt, enheter, håndtering av målegrenser, manglende resultater,
rapportrevisjoner og prøvenummerserier med fagansvarlig. Skaff faktiske
rapporter og API-kontrakt med autentisering, kvitteringsformat, regler
for retry og idempotens. Avklar om og hvordan OCR-uttrekk skal godkjennes
manuelt, og krav til lagring og sletting av sensitive lokale kjøringsfiler.
`report_specs/test-payload.v4.json` er den foreløpige testkontrakten.
Testmottakeren kan også lese v1, v2 og v3.

## Fasit og modeller

`evaluation/gold.v1.json` dekker 15 visuelt kontrollerte rader i to
syntetiske rapporter. De tre øvrige PDF-ene har regelbasert uttrekk for intern metode.
Kjør samme evaluering på alle nedlastede modeller slik:

```sh
venv/bin/python evaluate.py --output /tmp/loraedge-evaluation.json \
  gemma3:4b hf.co/Qwen/Qwen3-4B-GGUF:Q4_K_M ministral-3:8b
```

Gemma 3 er pilotens standardmodell. Se [modellkartlegging og resultater](evaluation/README.md)
og [sammenligningen per prøve](evaluation/results-v1.json) fra den opprinnelige
cesium-piloten.
