# loraEdge

Lokal behandling av isotopresultater i de fem syntetiske PDF-ene. Avsenderens
nettleserskjerm viser original-PDF, prøver og analyseresultater, med lenker
til kildesider. Kun eksplisitt godkjente, validerte rapporter går til
testmottakeren. [Teknisk dokumentasjon](README.teknisk.md) beskriver
modulene, oppsettet og lagringen.

## Hurtigstart med MQTT

**Macen (tibstud14)** kjører Ollama, gjennomgangen og én Mosquitto-instans
med to lyttere. Etter godkjenning sender gjennomgangen JSON til Mosquitto
på `localhost:1883`. Mottakeren kobler seg til samme Mosquitto-instans
via Macens Tailscale-adresse og abonnerer på rapportene der. PDF og
analyse blir på Macen.

Kjør kommandoene fra prosjektmappa `loraEdge` på hver maskin. Legg en lokal
`.env` med testinnstillingene på begge maskinene. Fila er ignorert av Git
og må derfor legges på mottakermaskinen separat. Kjør `source .env` i hver
ny terminal som skal starte avsenderen eller mottakeren.

### 1. Start mottakeren på den andre maskinen

Sjekk først at maskinen når Mosquitto på Macen:

```sh
nc -vz tibstud14.taile118ca.ts.net 1883
```

Når porttesten lykkes, start mottakeren:

```sh
source .env
LORAEDGE_STATE=.loraedge/tailscale-v4 \
  venv/bin/python loraedge.py receiver-mqtt \
  --broker tibstud14.taile118ca.ts.net
```

Vent på «MQTT-mottaker lytter» før du godkjenner den første rapporten.

### 2. Start gjennomgangen på Macen

Med Mosquitto i gang velger du **én** av disse kommandoene:

**Regler**

```sh
source .env
LORAEDGE_STATE=.loraedge/tailscale-v4 \
  venv/bin/python loraedge.py review-mqtt \
  --broker localhost --extractor rules
```

**Modell-først**

```sh
source .env
LORAEDGE_STATE=.loraedge/tailscale-v4 \
  venv/bin/python loraedge.py review-mqtt \
  --broker localhost --extractor model-first
```

### 3. Bytt til lokal mottaker på Macen

Når den første rapporten er mottatt, stopp fjernmottakeren med **Ctrl+C**.
La gjennomgangen fortsette. Start den lokale mottakeren i en egen terminal
på Macen:

```sh
source .env
LORAEDGE_STATE=.loraedge/tailscale-v4 \
  venv/bin/python loraedge.py receiver-mqtt --broker localhost
```

Vent på «MQTT-mottaker lytter», og godkjenn en annen syntetisk rapport.
Da kan du kontrollere begge leveransene uten at en tidligere
leveringskvittering påvirker den andre testen.

[Se oppsett av Mosquitto, tilkobling og passord](README.teknisk.md#mqtt-over-tailscale).

---

## Det faglige utgangspunktet

**loraEdge** undersøker om en lokal språkmodell kan gjøre informasjonsuttrekk
mer robust på tvers av dokumenter med ulik struktur og språkbruk. En verdi
får ofte sin betydning fra flere steder i dokumentet. Tallet kan stå i en
tabellcelle, enheten i kolonneoverskriften og en viktig avgrensning i en
fotnote. Uttrekk handler derfor om å finne både verdien og opplysningene
som gjør at den kan tolkes riktig.

Hypotesen er at en språkmodell kan foreslå hvilke opplysninger som hører
sammen, også når overskrifter, begreper og plassering varierer. For en
måleverdi innebærer det å koble tallet til hva som er målt, hvilken enhet
som er brukt, og hvilken prøve eller periode verdien gjelder. Hvert forslag
knyttes til et sted i dokumentet, slik at det kan kontrolleres mot kilden.

I **loraEdge** sjekker programmet forslagene mot faste krav til blant annet
kildestøtte, enhet og obligatoriske felt. En fagperson godkjenner resultatet
før levering. Ved å sammenligne uttrekket med et manuelt kontrollert
fasitsett kan vi undersøke hvor godt modellen håndterer variasjon, og hvor
det fortsatt trengs regler eller faglig vurdering.

Analysen kjøres ved datakilden. Ollama kjører språkmodellen på samme maskin
som leser dokumentet. Originalen og arbeidsdataene blir der, og de godkjente,
strukturerte dataene sendes videre.

---

## Fra PDF-rapport til data du kan bruke

En PDF er laget for å leses side for side. Når mange rapporter skal
sammenlignes, må noen finne riktig prøve, lese tallet med enheten og
registrere det sammen med datoen. loraEdge gjør klar et førsteutkast til
den registreringen. Du får originalen ved siden av utkastet og avgjør
hva som kan sendes videre.

### Slik samarbeider programmet, språkmodellen og fagpersonen

1. **Programmet finner kildene.** Det henter tekst og tabellrader fra
   PDF-en og tar vare på hvilken side de kommer fra. Prøvenummeret
   knytter en måling til opplysningene om prøven.
2. **Uttrekket kan følge to spor.** Vanlig oppstart bruker regler
   for kjente rapportoppsett. Med **Modell-først** får Ollama lese
   tekst og tabeller og foreslå hvilke opplysninger som hører sammen.
   De etablerte reglene kan overta hvis forslaget ikke kan bekreftes.
3. **Programmet sjekker forslaget, og du godkjenner.** Programmet sjekker
   at talltekst, prøve, enhet og dato stemmer med kilden. Du sammenligner
   resultatet med PDF-en og godkjenner før noe sendes. Modellen kjører
   lokalt på samme maskin som leser PDF-en.

### Eksempel fra en prøverapport

I [708878_syntetisk_layout.pdf](dropBox/syntetic/708878_syntetisk_layout.pdf) står det `<24 Bq/kg vv` for prøve 1. Prøvelisten sier at materialet er
tyttebær og at prøve 1 og 2 er slått sammen. Programmet beholder
merknaden, og målegrensen blir registrert på prøve 1, der resultatet står.

| Opplysning | Klart for registrering |
| --- | --- |
| Prøve og materiale | Prøve 1 · tyttebær |
| Analytt, det laboratoriet leter etter | Cesium 137 |
| Uttaksdato | 16.05.2030 |
| Resultat | Mindre enn 24 Bq/kg våtvekt |
| Kilde | Side 1 · originalteksten `<24 Bq/kg vv` |
| Rapportreferanse i PDF-en | DEMO−0005 |

Cesium 137 er et eksempel fra denne filen. Isotopnavnet leses fra
analysekolonnen i hver PDF, og én prøve kan ha flere analyserader.
Verdien `24` og tegnet `<` får hvert sitt felt. Dermed kan et system
skille en målegrense fra en målt verdi når resultatene brukes senere.

### Hvor språkmodellen passer inn

![Komponentdiagram som viser språkmodellen som del av lokal PDF-behandling, kildekontroll og godkjent levering](docs/modulskisse.svg)

[Åpne modulskissen i full størrelse](docs/modulskisse.svg) ·
[Les om modulene og modellvalget](README.teknisk.md#modulskisse)

På høyre side viser skissen hva som kan skje med dataene etter
godkjenning. I planlagt drift sendes bare godkjente rapportdata over
brannmurgrensen til et REST API via HTTPS. **Receive-laget** tar imot
JSON og klargjør den for **Ingest-laget**, som registrerer rapportdataene
i PostgreSQL. Derfra kan dbt teste datakvaliteten og klargjøre dataene for
videre bruk. Dette er det planlagte mottaket. Dagens pilot bruker et
lokalt testmottak med SQLite. Det lagrer rapportene og husker tidligere
leveringer også etter omstart. [Se hvor mottaket lagrer JSON](README.teknisk.md#lagring-og-duplikater).

Forskjellen ligger i **hvem som finner feltene**. I regelsporet har
Python allerede funnet prøvenummeret, datoen og cellen med
`<24 Bq/kg vv` før et eventuelt modellkall. I Modell-først får Ollama
tekstlinjene og tabellene og må selv foreslå hvilken rad som er en
prøve, hvor målingen står, og hvilken dato som hører til. Python
sjekker kildene og bygger de samme rapportfeltene for mottaket.

### Hva dette gjør mulig

Når flere rapportoppsett ender i de samme feltene, kan mottaket samle
dataene fra mange filer. Da kan man for eksempel finne alle tyttebærprøver
fra et bestemt år, sammenligne resultater over tid og gå tilbake til
originalen ved behov. Det kan redusere manuell avskrift og gi fagpersonen
mer tid til å vurdere avvik og tvetydige resultater. Nye rapportoppsett
må prøves mot manuelt kontrollerte eksempler før de tas i bruk. Ukjente
måleenheter eller uavklarte radkoblinger sendes til lokal gjennomgang.

---

## Datavern og brannmur

**Rapportene analyseres der de ligger.** PDF-en leses på avsenderens
maskin, og Ollama kjører den nedlastede språkmodellen på samme maskin.
loraEdge kobler til Ollama på `127.0.0.1:11434`. Oppstarten slår av
Ollamas skyfunksjoner med `OLLAMA_NO_CLOUD=1`. Original-PDF-en, sidetekst,
modellforespørselen og det rå modellsvaret blir på avsenderen.
[Ollama om lokal kjøring og skyfunksjoner](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features)

**Du styrer hva som sendes.** Du sammenligner uttrekket med originalen
og godkjenner. Mottaket får deretter de ferdige rapportdataene i et
fast format, og avsenderen får en kvittering tilbake.

I det planlagte oppsettet ligger avsenderen og Ollama innenfor
virksomhetens brannmur. Det er leveringen av godkjente rapportdata og
kvitteringen tilbake som krysser grensen via REST API over HTTPS.
Den lokale HTTP-testen foregår på samme maskin. I MQTT-testen går
godkjente data og kvitteringer mellom Macen (tibstud14) og valgt mottakermaskin via Tailscale.

[Se hvordan lokal Ollama-drift og brannmurgrensen kontrolleres](README.teknisk.md#ollama-og-brannmurgrensen)

---

## Språkmodellene i Ollama

Ollama er programmet som kjører språkmodellene på avsenderens maskin.
loraEdge velger én modell om gangen. Modellen får en faginstruks og
enten utvalgte resultatrader eller et bredere tekstutdrag, avhengig av
uttrekkssporet.
Programmet kontrollerer deretter svaret mot PDF-en før fagpersonen ser
uttrekket. Modellvalget endrer ikke hvilke felter mottaket får.

### Hvor kommer modellene fra?

- **Gemma 3 4B** ble lansert av **Google DeepMind** i mars 2025. Gemma 3
  bygger på forskning fra Gemini-familien. Google beskriver trening på
  egne TPU-akseleratorer og oppgir **4 billioner treningstokens** for
  4B-varianten. Treningsgrunnlaget omfatter blant annet nettinnhold på
  over 140 språk, kode, matematikk og bilder. [Lanseringen fra Google](https://blog.google/innovation-and-ai/technology/developers-tools/gemma-3/) · [Gemma 3-modellkortet](https://gemma.ai/models/gemma-3/)
- **Qwen3 4B** kommer fra **Qwen-teamet i Alibaba Cloud**, som lanserte
  Qwen3 i april 2025 som etterfølger til Qwen2.5. Teamet beskriver et
  treningsgrunnlag på omtrent **36 billioner tokens** på 119 språk og
  dialekter. Det omfatter blant annet tekst hentet fra PDF-er og
  maskinlagde eksempler innen matematikk og programmering. [Qwen3-lanseringen](https://qwenlm.github.io/blog/qwen3/) · [Qwen3s tekniske rapport](https://arxiv.org/html/2505.09388v1#S3)
- **Ministral 3 8B** ble lansert av **Mistral AI**, med base i Paris, i
  desember 2025. Familien er laget for å kunne kjøres på lokalt utstyr.
  Mistral oppgir **over 10 billioner teksttokens** for 8B-familien i sin
  treningsoversikt. Dataene omfatter blant annet Common Crawl,
  fagmateriale, maskinlagde eksempler og bilder. [Mistral 3-lanseringen](https://mistral.ai/news/mistral-3/) · [Mistrals treningsoversikt for 8B](https://legal.mistral.ai/documents/Ministral%203%20-%208B%20-%20Public%20Summary%20of%20Training%20Content.docx.pdf)

En billion er tusen milliarder. Tallene over beskriver datamengden
produsentene brukte under trening. Kildene oppgir hvem som utviklet
modellene og hva de opplyser om treningen. Vi har ikke bekreftet det
fysiske datasenteret for noen av modellene. I loraEdge bruker vi ferdig
trente modeller lokalt.

### Hvor mye kan de lese om gangen?

Et **token** er en liten del av teksten, for eksempel et ord, en orddel
eller et tegn. **Kontekstvinduet** er arbeidsplassen for én forespørsel.
Faginstruksen, tekstutdraget og svaret bruker plass i samme vindu.

| Modell | Oppgitt kontekstgrense | Regler / Modell-først |
| --- | --- | ---: |
| **Gemma 3 4B** | 131 072 tokens, omtalt som 128K. [Google](https://gemma.ai/models/gemma-3/) | 4 096 / 8 192 |
| **Qwen3 4B** | 32 768 som grunninnstilling og opptil 131 072 med YaRN, en egen innstilling for lengre kontekst. Den lokale GGUF-pakken oppgir 40 960 i pakkens konfigurasjon. [Qwens modellkort](https://huggingface.co/Qwen/Qwen3-4B-GGUF) · [Pakkens Ollama-parametre](https://huggingface.co/Qwen/Qwen3-4B-GGUF/blob/main/params) | 4 096 / 8 192 |
| **Ministral 3 8B** | 262 144 tokens, omtalt som 256K. [Mistrals modellkort](https://huggingface.co/mistralai/Ministral-3-8B-Instruct-2512) | 4 096 / 8 192 |

På vår **MacBook Air med Apple M4 og 16 GB delt minne** bruker det
avgrensede modellkallet i regelsporet **4 096 konteksttokens** med en
øvre grense på **2 500 genererte tokens**. Modell-først bruker
**8 192 konteksttokens** og kan generere opptil **3 600 tokens**.
Instruks, tekst og svar må få plass i samme vindu.

Et lengre vindu krever mer arbeidsminne i tillegg til plassen som trengs
for selve modellen. I Ollama er de dokumenterte standardene 4K ved
under 24 GiB grafikkminne, 32K fra 24 til under 48 GiB, og 256K fra
48 GiB. Det er standardinnstillinger i Ollama. loraEdge angir sin egen
innstilling, og modellens egen grense gjelder fortsatt. Vi har ikke
målt maksimal kontekst eller minnebruk for hver modell på M4-maskinen.
[Ollamas dokumentasjon om kontekst og minne](https://docs.ollama.com/context-length)

### Hva vi har testet lokalt

| Språkmodell | Lokal størrelse | Hva vi har sett i loraEdge |
| --- | ---: | --- |
| **Gemma 3 4B** · `gemma3:4b` | 3,4 GB | Standard i piloten. Traff alle 15 fasitradene og brukte kortere samlet tid enn Qwen3 i den første sammenligningen. |
| **Qwen3 4B** · `hf.co/Qwen/Qwen3-4B-GGUF:Q4_K_M` | 2,5 GB | Traff også alle 15 fasitradene. Den minste modellfila, og et alternativ når vi vil sjekke samme type uttrekk med en annen modell. |
| **Ministral 3 8B** · `ministral-3:8b` | 6,0 GB | Traff 7 av 15 fasitrader. Den utelot blant annet enheter og deler av resultatteksten. Valideringen stoppet rapporten med avvik. |

En rad telte som riktig når blant annet verdi, enhet og dato stemte med
det manuelt kontrollerte fasitsettet. Tallene kommer fra den første testen
med to syntetiske rapporter. De gir et foreløpig grunnlag for modellvalget
på denne maskinen. Flere rapportoppsett og virkelige prøvesvar må testes
før resultatene kan generaliseres. Filstørrelsen er plassen modellen tar på disken i det komprimerte
formatet vi bruker. Minnebruk og kjøretid avhenger også av konteksten og
kjøringen.

### Ollama står klar i bakgrunnen

Ollama kan stå i bakgrunnen på Macen, på samme måte som Mosquitto.
Ollama venter på lokale analyseforespørsler. Mosquitto venter på
MQTT-meldinger. Når loraEdge ber Ollama analysere en rapport, laster
Ollama den valgte modellen fra disk hvis den trengs. Etter at svaret er
klart, ber loraEdge Ollama frigjøre modellen fra minnet. Ollama fortsetter
å lytte og kan laste modellen på nytt ved neste forespørsel.

- `ollama list` viser modellene som er tilgjengelige på disk.
- `ollama ps` viser modellene som er lastet i minnet akkurat nå. Hvis
  kommandoen svarer med bare kolonneoverskriftene, kjører tjenesten
  fortsatt og ingen modeller er lastet.

[Se fasit, modellvalg og kjørekommandoer i den tekniske README-en](README.teknisk.md#fasit-og-modeller).

---

## Oppstart

Kjør kommandoene fra prosjektmappa `loraEdge`. Se
[teknisk oppsett](README.teknisk.md#lokalt-oppsett) hvis Python-miljøet
eller Ollama må settes opp.

### Velg uttrekksspor

| Spor | Hva skjer |
| --- | --- |
| **Regler** · standard | Python finner opplysningene med etablerte regler for kjente rapportoppsett. Noen av dem bruker et avgrenset Ollama-kall etter at feltene er funnet. |
| **Modell-først** · utprøving | Ollama får mer av PDF-teksten og foreslår feltene med kildehenvisninger. Hvis kontrollen stopper forslaget, prøver programmet reglene. |

`--extractor` velger uttrekkssporet. Du velger også hvordan du vil
sende rapporten. `review` bruker lokal HTTP, mens `review-mqtt`
sender via Mosquitto over Tailscale. Begge uttrekkssporene kan brukes
med begge transportene. Mottakeren bruker samme rapportformat.

### Lokal test med HTTP

Start testmottakeren i én terminal:

```sh
LORAEDGE_STATE=.loraedge/gjennomgang-v4 venv/bin/python loraedge.py receiver_v2
```

La mottakeren stå åpen. Velg **én** av disse kommandoene i en annen
terminal:

**Regler**

```sh
LORAEDGE_STATE=.loraedge/gjennomgang-v4 \
  venv/bin/python loraedge.py review --extractor rules
```

**Modell-først**

```sh
LORAEDGE_STATE=.loraedge/gjennomgang-v4 \
  venv/bin/python loraedge.py review --extractor model-first
```

[Se hurtigstarten for MQTT](#hurtigstart-med-mqtt).

### Bruk gjennomgangen

`LORAEDGE_STATE` velger den lokale testjournalen. Behold samme verdi ved
omstart hvis du vil beholde historikken. Stopp avsenderen med **Ctrl+C**
før du bytter uttrekksspor. Mottakeren kan fortsette å kjøre.

Åpne [gjennomgangen på avsenderen](http://127.0.0.1:8766/) og legg en PDF
direkte i `dropBox/`. Velg en fil med status «Klar til kontroll».
Sammenlign uttrekket med originalen, merk av kontrollen og trykk
«Godkjenn og send til testmottaker».

Skjermen viser «Modell-først» når programmet godtar modelluttrekket.
«Regler etter modellforsøk» betyr at reglene overtok, med en forklaring
på hvorfor. For et modelluttrekk bekrefter du også at alle relevante
rader er med før sending.

---

## Videre arbeid med fritekst

[Prioritert arbeidsliste for rapportgjenkjenning](README.arbeid_videre.md)

Vi beholder regelsporet for de kjente rapportene. Videre vil vi teste
Ollama som analysehjelp for **prøvenavn, innsenders merking, beskrivelser,
merknader og annen fritekst** som kan stå ulike steder i PDF-en. Målet
er at modellen kan foreslå hva teksten betyr, hvilken prøve den
tilhører og hvor opplysningen står.

Den nye modellen for uttrekk gjør allerede et første forsøk på å finne
prøver og felt i teksten. Den bredere tolkningen av fritekst er neste
utprøving. Programmet skal fortsatt kontrollere tall, enheter og
kildehenvisninger, og fagpersonen godkjenner resultatet. Vi tester nye
oppsett mot et manuelt kontrollert fasitsett før vi avgjør om de bør
bruke modellsporet fast eller få egne regler.

---

## Filflyten i dropBox

![Flytskjema for PDF-kø, godkjenning, kvittering og flytting i dropBox](docs/dropbox-flyt.svg)

[Åpne detaljskissen i full størrelse](docs/dropbox-flyt.svg)

[Les hvordan filflyten holder PDF og modellbehandling innenfor brannmurgrensen](#datavern-og-brannmur).

### Hvorfor kan «Analyserer» stå en stund?

Nettleseren sjekker status hvert sekund. Avsenderen analyserer én PDF om
gangen, så andre filer kan vise **I kø** mens de venter. Rapportene som
bruker språkmodellen, kan bruke lengre tid fordi Ollama må laste modellen
og deretter tolke resultatradene. Ollama-serveren kan stå klar i bakgrunnen
selv om selve modellen er frigjort fra minnet mellom rapportene.
I Modell-først får modellen mer tekst og må selv lete etter feltene.
Hvis forslaget stoppes, kommer regeluttrekket i tillegg. Det kan derfor
ta lengre tid enn vanlig oppstart. Når resultatet er klart, oppdateres
siden automatisk til **Klar til kontroll**.

| Mappe | Hva skjer med filen? |
| --- | --- |
| `dropBox/` | PDF-er venter her mens de analyseres, kontrolleres og sendes. Ved manglende kvittering blir PDF-en liggende slik at du kan prøve igjen. |
| `dropBox/prosessed/` | Originalen flyttes hit når mottakeren har kvittert, også ved en bekreftet gjentatt levering. Den forsvinner fra køen. |
| `dropBox/failed/` | Uleselige filer, valideringsstopp og leveringskonflikter flyttes hit. Filene blir liggende urørt. Gjennomgangen viser en melding om flyttingen, og årsaken lagres i kjøringsfilen. |

Hvis Ollama midlertidig er utilgjengelig, blir filen liggende i innboksen.
Start Ollama og velg **Analyser PDF på nytt**. Endres en PDF i køen,
starter avsenderen en ny analyse, og du må kontrollere og godkjenne på nytt.
Filene flyttes med originalt navn når det er ledig. Ved navnekollisjon får
den nye filen et nummer i navnet.

### Meldingshistorikk

På en bred skjerm vises PDF-en til venstre, uttrekket i midten og de
siste 50 meldingene i en smal kolonne til høyre. Historikken viser
filnavn og tidspunkt. På smale skjermer ligger den under uttrekket. Nye leveringer vises i grønt, duplikater i rødt og feil eller
manglende kvittering i gult. Meldinger blir liggende når nye kommer til.
Historikken beholdes ved omstart når du bruker samme `LORAEDGE_STATE`.

### Hvordan vet mottakeren at rapporten er sendt før?

Testmottakeren lagrer rapportdataene i `received.sqlite`. Når du
godkjenner og sender en kopi, kjenner mottakeren igjen rapportreferansen
gjennom en fast nøkkel. Du kan gi PDF-en et nytt filnavn og fortsatt få
samme gjenkjenning.

| Hva mottakeren finner | Hva skjer? |
| --- | --- |
| Rapporten er ny | Den registreres og vises i grønt. |
| Rapporten har samme nøkkel og samme innhold | Den vises som **Allerede registrert** i rødt, og den eksisterende registreringen brukes. PDF-kopien flyttes til `prosessed/`. |
| Rapporten har samme nøkkel og endret innhold | Leveringen stoppes på grunn av endret innhold. PDF-en flyttes til `failed/` for gjennomgang. |

Vanlig omstart bevarer journalen. Bruk samme verdi for `LORAEDGE_STATE`
når du vil fortsette i samme testjournal. En annen mappe gir et eget
mottak med sin egen historikk. Se [hvordan lagringen virker](README.teknisk.md#lagring-og-duplikater).

---

## Eksempelfiler

De fem PDF-ene ligger i `dropBox/syntetic/`. Kopier en fil til
`dropBox/` for å teste hele filflyten.

- [708878_syntetisk_layout.pdf](dropBox/syntetic/708878_syntetisk_layout.pdf)
- [VI_PS_2026_21_135_syntetisk_layout.pdf](dropBox/syntetic/VI_PS_2026_21_135_syntetisk_layout.pdf)
- [Rapport_P2609482_1_syntetisk_layout.pdf](dropBox/syntetic/Rapport_P2609482_1_syntetisk_layout.pdf)
- [Rapport_P261107_1_syntetisk_layout.pdf](dropBox/syntetic/Rapport_P261107_1_syntetisk_layout.pdf)
- [Rapport_P2610835_1_syntetisk_layout.pdf](dropBox/syntetic/Rapport_P2610835_1_syntetisk_layout.pdf)
