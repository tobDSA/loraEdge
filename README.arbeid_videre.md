# Arbeid videre med rapportgjenkjenning

[Brukerforklaring og oppstart](README.md) · [Teknisk README](README.teknisk.md)

Målet er å kunne behandle flere rapportoppsett med mindre arbeid per
variant. Vi beholder **Regler** for oppsettene vi allerede kjenner. På
nye oppsett lar vi **Modell-først** prøve å finne relevante opplysninger
med kildehenvisninger. Vi bruker feileksemplene til å avgjøre om vi
trenger en bedre faginstruks, et tydeligere tekstuttrekk eller en ny regel.

I demoen bruker vi Gemma 3 som standard. Neste sammenligning gjelder
Gemma 3 og Qwen3 på fritekst og ukjente rapportoppsett. Den første
testevalueringen dekker primært cesiumrader i to syntetiske rapporter.
[Modellkartlegging og tidligere resultater](evaluation/README.md)

---

## 1. Lag et fasitsett med fritekst

- [ ] Velg syntetiske eller anonymiserte rapporter med ulike
      tabelloppsett, fritekst og opplysninger fordelt over flere sider.
      Ta med minst ett krevende eksempel med skannede eller utydelige sider.
- [ ] Marker prøvenavn, innsenders merking, materiale, beskrivelse,
      merknad og dato der de er faglig relevante. Noter prøve-ID,
      sidenummer og den nøyaktige kildeteksten.
- [ ] Ta med vanlige avvik som prøver slått sammen, tomme resultatceller,
      flere isotoper per prøve, fotnoter og rapportmerknader som gjelder
      hele rapporten.
- [ ] Sett til side en gruppe rapporter med hele oppsett som holdes
      utenfor arbeidet med instruksen og reglene. Bruk dem til slutt
      for å måle om uttrekket overføres til nye rapporter.

En fasitrad bør inneholde **filnavn, prøve-ID, felt, originaltekst, side
og forventet verdi eller tolkning**. Merk tvetydige tilfeller som
«krever faglig vurdering».

## 2. La modellen foreslå og vise kilden

- [ ] Bruk den [felles faginstruksen](report_specs/model-first.v1.md) til
      å beskrive hvilke tekstfelt vi trenger. Skill mellom opplysninger
      om hele rapporten og opplysninger om én prøve.
- [ ] Be modellen returnere originaltekst og kilde for hvert forslag,
      sammen med eventuell tolkning. På kontrollskjermen skal
      fagpersonen kunne se begge deler ved siden av originalen.
- [ ] Test hvordan sidetall, tabelloverskrifter og nærliggende linjer
      kan hjelpe modellen når beskrivelse, dato og resultat står
      forskjellige steder.
- [ ] Utvid kildekontrollen for tekstfeltene. Finnes teksten på oppgitt
      side, og kan den knyttes entydig til den oppgitte prøven?
      Tvetydige koblinger skal vises for faglig gjennomgang.

Eksempel: «Prøve 1 og 2 slått sammen» skal bevares som originaltekst.
At merknaden beskriver sammenslåing, kan vises som en foreslått tolkning
med henvisning til prøveraden.

---

## 3. Sammenlign modellen og reglene på de samme rapportene

- [ ] Kjør **Regler**, **Modell-først med Gemma 3** og **Modell-først
      med Qwen3** på de samme filene. Bruk samme instruks og fasit for
      de to modellene.
- [ ] Rapporter resultat per felt og per rapport. Mål riktige felt,
      feil prøvekoblinger, utelatte opplysninger og forslag uten støtte
      i kilden. Registrer hvor ofte reglene må overta.
- [ ] Mål tiden fra analysekøen starter uttrekket til «Klar til
      kontroll» eller stopp. Noter om modellen var lastet og om
      kjøringen brukte regelreserve. Hold ventetid i køen separat.
- [ ] Test til slutt på rapportene som var holdt utenfor. Sammenlign også
      med kjente rapporter for å fange opp endringer i fungerende uttrekk.

## 4. Bruk feilene til å velge neste tiltak

| Hva feilet? | Hva undersøker vi først? |
| --- | --- |
| Teksten mangler eller kommer ut i feil rekkefølge | Bedre tekst-, tabell- eller OCR-uttrekk. |
| Modellen ser teksten, men velger feil felt | En tydeligere faginstruks og eksempler fra flere oppsett. |
| Opplysningen finnes, men havner på feil prøve | Bedre kildekobling og visning av prøvekontekst. |
| Fordelingen mellom rapportfelt og prøvefelt er usikker | Bedre definisjoner i fasiten og gjennomgang med fagpersonen. |
| Et gjenkjennelig oppsett feiler gjentatte ganger | Vurder en uttrekksregel som kan gjenbrukes for samme oppsett. Legg til en regresjonstest. |

- [ ] Bruk kjøringsfilene til å skille modellfeil fra utilgjengelig
      Ollama, OCR-problemer og manglende mottakskvittering.
- [ ] Dokumenter hvorfor en ny regel trengs, hvilke rapportoppsett den
      dekker, og hvilket feileksempel som ble rettet.
- [ ] Vurder finjustering etter at vi har målt hva bedre kildeutdrag,
      instruks og regelreserve faktisk gir.

---

## Kontroller før et nytt uttrekk brukes i demo eller drift

- [ ] Fagpersonen kan åpne originalen og spore hvert relevant felt.
- [ ] Skjermen viser hvilket uttrekksspor som ga resultatet og hvorfor
      det eventuelt ble brukt regler etter modellforsøket.
- [ ] Godkjenningen er eksplisitt, og usikre felt vises for gjennomgang.
- [ ] PDF, modellinput og rått modellsvar behandles lokalt. Kun godkjente
      rapportdata leveres til mottaket.
- [ ] Kjente rapporter fungerer fortsatt, og resultatet fra de nye
      oppsettene er sjekket mot fasit.

**Første arbeidsoppgave:** Velg noen representative PDF-er, marker navn,
merking og merknader manuelt, og kjør de samme filene med Gemma og Qwen.
Da får vi et grunnlag for å prioritere det første fritekstfeltet.
