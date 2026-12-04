# loraEdge

Lokal behandling av isotopresultater i de fem syntetiske PDF-ene. Avsenderens
nettleserskjerm viser original-PDF, prøver og analyseresultater, med lenker
til kildesider. Kun eksplisitt godkjente, validerte rapporter går til
testmottakeren. [Teknisk dokumentasjon](README.teknisk.md) beskriver
modulene, oppsettet og lagringen.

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
2. **Språkmodellen tolker relevante rader.** I to av pilotrapportene om
   radioaktivitet i fôr og næringsmidler får modellen resultatradene og
   en faginstruks. Instruksen sier hvilke opplysninger vi trenger, og
   hvordan målegrenser og tomme celler skal forstås. Modellen foreslår
   hvilke kilder som hører til hvilke felt. I de andre rapportoppsettene
   bruker programmet faste tabellregler.
3. **Programmet sjekker forslaget, og du godkjenner.** Programmet sjekker
   at talltekst, prøve, enhet og dato stemmer med kilden. Du sammenligner
   resultatet med PDF-en og godkjenner før noe sendes. Både PDF-en og
   språkmodellen behandles lokalt på avsenderen.

### Eksempel fra en prøverapport

I [708878_syntetisk_v031.pdf](dropBox/syntetic/708878_syntetisk_v031.pdf) står det `<24 Bq/kg vv` for prøve 1. Prøvelisten sier at materialet er
tyttebær og at prøve 1 og 2 er slått sammen. Programmet beholder
merknaden, og målegrensen blir registrert på prøve 1, der resultatet står.

| Opplysning | Klart for registrering |
| --- | --- |
| Prøve og materiale | Prøve 1 · tyttebær |
| Analytt, det laboratoriet leter etter | Cesium 137 |
| Uttaksdato | 16.08.2025 |
| Resultat | Mindre enn 24 Bq/kg våtvekt |
| Kilde | Side 1 · originalteksten `<24 Bq/kg vv` |
| Rapportreferanse i PDF-en | 2025-21-134/TX127 |

Cesium 137 er et eksempel fra denne filen. Isotopnavnet leses fra
analysekolonnen i hver PDF, og én prøve kan ha flere analyserader.
Verdien `24` og tegnet `<` får hvert sitt felt. Dermed kan et system
skille en målegrense fra en målt verdi når resultatene brukes senere.

### Hva dette gjør mulig

Når flere rapportoppsett ender i de samme feltene, kan mottaket samle
dataene fra mange filer. Da kan man for eksempel finne alle tyttebærprøver
fra et bestemt år, sammenligne resultater over tid og gå tilbake til
originalen ved behov. Det kan redusere manuell avskrift og gi fagpersonen
mer tid til å vurdere avvik og tvetydige resultater. Nye rapportoppsett
må prøves mot manuelt kontrollerte eksempler før de tas i bruk. Ukjente
måleenheter eller uavklarte radkoblinger sendes til lokal gjennomgang.

---

## Oppstart

Kjør kommandoene fra prosjektmappa `loraEdge`. Hvis Python-miljøet eller
Ollama må startes eller settes opp, se [teknisk oppsett](README.teknisk.md#lokalt-oppsett).

```sh
# Terminal 1: testmottaker
LORAEDGE_STATE=.loraedge/gjennomgang-v4 venv/bin/python loraedge.py receiver_v2

# Terminal 2: gjennomgang på avsenderen
LORAEDGE_STATE=.loraedge/gjennomgang-v4 venv/bin/python loraedge.py review
```

Åpne [gjennomgangen på localhost](http://127.0.0.1:8766/) og legg en PDF
direkte i `dropBox/`. Avsenderen oppdager nye filer og analyserer dem
automatisk én om gangen. Hvis flere PDF-er ligger i køen, vises de
side om side øverst. Velg en fil med status **Klar til kontroll**.
Sammenlign prøver, tall, enheter og datoer med originalen, merk av
kontrollen og trykk **Godkjenn og send til testmottaker**.

### Filflyten i dropBox

![Flytskjema for PDF-kø, godkjenning, kvittering og flytting i dropBox](docs/dropbox-flyt.svg)

[Åpne detaljskissen i full størrelse](docs/dropbox-flyt.svg)

#### Hvorfor kan «Analyserer» stå en stund?

Nettleseren sjekker status hvert sekund. Avsenderen analyserer én PDF om
gangen, så andre filer kan vise **I kø** mens de venter. Rapportene som
bruker språkmodellen, kan bruke lengre tid fordi Ollama må laste modellen
og deretter tolke resultatradene. Ollama-serveren kan stå klar i bakgrunnen
selv om selve modellen er frigjort fra minnet mellom rapportene.
Rapporter med faste tabellregler går vanligvis raskere. Når resultatet
er klart, oppdateres siden automatisk til **Klar til kontroll**.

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

## Eksempelfiler

De fem PDF-ene ligger i `dropBox/syntetic/`. Kopier en fil til
`dropBox/` for å teste hele filflyten.

- [708878_syntetisk_v031.pdf](dropBox/syntetic/708878_syntetisk_v031.pdf)
- [VI_PS_2026_21_135_syntetisk_v031.pdf](dropBox/syntetic/VI_PS_2026_21_135_syntetisk_v031.pdf)
- [Rapport_P2609482_1_syntetisk_v031.pdf](dropBox/syntetic/Rapport_P2609482_1_syntetisk_v031.pdf)
- [Rapport_P261107_1_syntetisk_v031.pdf](dropBox/syntetic/Rapport_P261107_1_syntetisk_v031.pdf)
- [Rapport_P2610835_1_syntetisk_v031.pdf](dropBox/syntetic/Rapport_P2610835_1_syntetisk_v031.pdf)

[Modulskisse, språkmodeller og testskjema](README.teknisk.md#modulskisse)
