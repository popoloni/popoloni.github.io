# Atlante delle conoscenze v13.7.1

Data della revisione: **1 dicembre 2026**.

## Pacchetto da usare

| Situazione | Archivio |
|---|---|
| Il repository contiene la v13.6 pubblicata | `Knowledge_Atlas_v13_7_1_Delta_from_v13_6.zip` |
| Serve una copia completa, una nuova installazione o un confronto | `Knowledge_Atlas_v13_7_1_Complete.zip` |

Il delta è **cumulativo dalla v13.6**: contiene anche tutte le aggiunte di dicembre. Non occorre installare prima la v13.7. I file sono già generati e pronti per GitHub Pages; Python serve solo per una ricostruzione o un'anteprima locale facoltativa.

La base verificata è il commit `02ec3faa823ddc4091ac50384a6f1984c938c8b2` del repository `popoloni/popoloni.github.io`, messaggio `v 13.6`. Questo commit è stato nuovamente confrontato con il ramo pubblico il 1 dicembre 2026.

Entrambi gli ZIP contengono direttamente i percorsi del repository, senza una cartella contenitore aggiuntiva. Per il delta basta aggiungere e sostituire i file mantenendo quei percorsi. **Non sono necessarie cancellazioni manuali di file:** le entità ritirate sono state eliminate dai dati correnti; le vecchie pagine interessate contengono rimandi espliciti alla documentazione attuale.

## Cosa cambia

### Il volume sui loop è quello Packt

Il libro corrente è **Loop Engineering for AI Agents: Design Reliable Agentic AI Systems Beyond the Prompt**, Packt Publishing, ISBN della versione cartacea **9781808766411**. I suoi sei capitoli sono identificati da `PACKT:C01`–`PACKT:C06`.

L'edizione autopubblicata NDLE è rimossa dalla conoscenza attiva: 32 nodi e 411 archi incidenti. Non rimane come volume selezionabile, scheda di acquisto, voce ricercabile o entità nei tre export correnti del grafo. I dieci vecchi record B102–B111 e le venti occorrenze del vecchio libro sono rimossi.

Le guide delle pratiche rimangono. La revisione ricostruisce le associazioni pertinenti dai capitoli Packt e dalle pagine del companion ispezionate: il volume ha ora 30 associazioni capitolo–pratica. I riferimenti storici nei manoscritti originali non diventano citazioni del Packt. Otto archi di citazione verso l'edizione ritirata sono conservati nel registro della migrazione, fuori dal grafo corrente.

### ESA pubblicato è verificato

**Engineering Software with Agentic AI: Reliable Change with Coding Agents** era già presente, con l'ASIN corretto **B0HSPH86CG**. La verifica dei file finali conferma i suoi **12 capitoli, 8 missioni e 3 appendici**, i titoli, le pagine iniziali e la copertina.

La provenienza è aggiornata ai file finali **5.6.2** del **27 novembre 2026**. L'edizione commerciale resta la **prima edizione, 23 novembre 2026**; il numero 5.6.2 identifica la revisione di produzione. L'ISBN **9798145287479** è attribuito specificamente al PDF cartaceo 7×10 esaminato.

La pagina Amazon diretta non era recuperabile con lo strumento di consultazione. La corrispondenza tra volume pubblicato e ASIN è verificata attraverso l'annuncio pubblico dell'autore e i suoi file finali. Non è attribuita a una lettura diretta dei campi Amazon.

### Pratiche e fonti

I 18 capitoli Packt ed ESA partecipano ora alla stessa classificazione per pratiche delle altre raccolte. Sono presenti **775 associazioni fonte–pratica**, **84 pratiche collegate** e **621 record esaminati**: 540 con una o più associazioni e 81 esplicitamente fuori dal perimetro operativo delle pratiche. Ogni fonte classificata ha una sola associazione principale. I motivi delle esclusioni sono visibili nella mappa delle pratiche.

Sono mantenuti tutti gli aggiornamenti di dicembre: **26 nuovi record PoliMi, 4 nuovi articoli Pragmatic Engineer, 8 revisioni di fonti già presenti e 529 nuove relazioni**. Restano anche i due temi aggiunti a dicembre. La correzione delle edizioni non richiede ulteriori temi.

## Inventario finale

| Raccolta o struttura | Quantità |
|---|---:|
| Ricerca PoliMi, W | 255 |
| Addy Osmani, O | 62 |
| Pragmatic Engineer, P | 131 |
| Sito di Martin Fowler, F | 41 |
| Capitoli e file dei quattro volumi precedenti, B | 101 |
| Capitoli NDSE2, N | 13 |
| Capitoli Packt ed ESA, R | 18 |
| Pratiche, PAT | 84 |
| Libri nel catalogo corrente | 7 |
| Occorrenze storiche delle pratiche conservate | 67 |
| Temi | 37 |
| Nodi del grafo | 2.030 |
| Archi del grafo | 15.463 |
| Tipi di relazione | 334 |

Le associazioni editoriali, le citazioni letterali e i collegamenti presenti nei companion restano distinti. Una relazione con una pratica non dimostra l'efficacia empirica della pratica.

## Aggiornamento del repository v13.6

1. Conserva una copia del repository e verifica se ci sono modifiche locali da mantenere. Se usi Git, esegui `git status --short` prima di sovrascrivere file.
2. Estrai `Knowledge_Atlas_v13_7_1_Delta_from_v13_6.zip` in una cartella temporanea.
3. Copia **il contenuto** della cartella nella radice del repository v13.6, consentendo la sostituzione dei file. Mantieni `assets/`, `catalogues/`, `data/`, `source/` e `verification/` nelle loro posizioni. Non pubblicare soltanto la cartella `catalogues/`.
4. Controlla i file locali e, facoltativamente, apri un'anteprima con `python -m http.server 8000` dalla radice. Visita `http://localhost:8000/`.
5. Dopo la revisione, crea il commit e pubblicalo nel ramo configurato per GitHub Pages.

Esempio con Git e `unzip`, da adattare ai percorsi locali:

```bash
cd /percorso/popoloni.github.io
git status --short
git switch -c atlas-v13.7.1
unzip -o /percorso/Knowledge_Atlas_v13_7_1_Delta_from_v13_6.zip -d .
sha256sum -c SHA256SUMS.txt
git diff --stat
```

Il manifest `DELTA_MANIFEST_v13_7_1.json` elenca file aggiunti e sostituiti e conserva gli hash della base v13.6. Se hai modificato il repository dopo quella versione, confronta i file interessati prima di sovrascriverli. Il pacchetto completo può essere estratto in un'altra cartella per il confronto.

Dopo il controllo, il commit e il push rimangono una tua operazione di pubblicazione. Questa consegna non modifica il repository remoto.

## Controlli rapidi prima e dopo la pubblicazione

- La home indica **v13.7.1** e apre le note `UPDATE_v13_7_1_20261201.html`.
- `catalogues/volumes.html` elenca sette libri; il volume sui loop è Packt e non compare un volume NDLE storico selezionabile.
- `catalogues/volumes/v05.html` mostra sei capitoli Packt; `catalogues/volumes/v07.html` mostra ESA con dodici capitoli, missioni e appendici.
- `catalogues/practice-map.html` include la raccolta R e indica 621 record esaminati e 84 pratiche collegate.
- `catalogues/reviewed-chapters.html` permette di seguire i collegamenti fra capitoli, pratiche, temi e letture.
- I vecchi collegamenti a `V05-H`, B102–B111 e alle occorrenze ritirate conducono a rimandi espliciti alle entità correnti.
- `downloads.html` offre export correnti coerenti con il grafo visualizzato.

Se il browser mostra ancora la versione precedente dopo il deploy, ricarica ignorando la cache e verifica che la distribuzione GitHub Pages sia terminata.

## Registro dei checkpoint

| Checkpoint | Risultato |
|---|---|
| C1 — Identità e perimetro | Individuati i 32 nodi NDLE; separati dalle fonti autonome e da NDACA |
| C2 — Fonti pubblicate | Packt confermato a sei capitoli; ESA confrontato con PDF ed EPUB finali 5.6.2 |
| C3 — Relazioni | Ricostruite le associazioni Packt con prove nuove; citazioni originali conservate nel registro storico |
| C4 — Migrazione | Eliminati 411 archi incidenti; aggiunti 74 archi correnti; conservate tutte le aggiunte di dicembre |
| C5 — Verifica | Controlli sul grafo, sui collegamenti HTML, sugli export, sul browser e sulle pratiche registrati nei rapporti |
| C6 — Pacchetti | Ricostruzione da v13.6 e confronto dell'estrazione del delta con quella dell'archivio completo |

## Fonti e rapporti riproducibili

- `source/edition_correction_review.json`: decisioni, alias, modifiche ai record, nuove relazioni, locatori e verifica ESA.
- `source/december_review.json`: aggiornamento PoliMi e Pragmatic Engineer mantenuto integralmente.
- `data/updates/edition_retirement_v13_7_1.json`: registro storico della rimozione; non alimenta il catalogo corrente.
- `verification/edition_1371_release.json`: risultati della migrazione e copertura delle pratiche.
- `verification/edition_1371_independent.json`: controllo indipendente della correzione.
- `verification/edition_1371_navigation.json`: verifiche delle pagine e del browser, con JavaScript attivo e disattivo.
- `verification/edition_1371_packaging.json`: ricostruzione pulita, export e prova sugli ZIP effettivi.
- `SHA256SUMS.txt`: hash dei file distribuiti.

I rapporti e le note di rilascio delle versioni precedenti sono testimonianze di quelle versioni; i documenti correnti sono quelli indicati sopra.

## Ricostruzione tecnica facoltativa

Il sito consegnato è già compilato. Per riprodurlo a partire da una copia pulita della v13.6, applica gli input e gli script elencati in `verification/edition_1371_packaging.json`, poi esegui:

```bash
python -B source/automation/update_december.py --baseline /percorso/v13.6-pulita --destination .
python -B source/automation/update_edition_1371.py --destination .
python -B source/build_site.py
python -B source/check_1371_navigation.py --baseline /percorso/v13.6-pulita --report verification/edition_1371_navigation.json
```

Il controllo del browser richiede Playwright e Chromium; il parametro `--browser` consente di specificare il percorso di un eseguibile Chromium disponibile. Per la sola verifica statica usa `--static-only`. Le vecchie verifiche congelate restano riferite alla versione per cui sono state scritte.

Fonti pubbliche principali: [Packt su O’Reilly](https://www.oreilly.com/library/view/loop-engineering-for/9781808766411/), [companion Packt](https://github.com/popoloni/loopeng4aiagents), [annuncio ESA dell’autore](https://medium.com/@enrico.papalini/the-ai-agent-wrote-the-fix-would-you-ship-it-e33e107628dd), [companion ESA](https://github.com/popoloni/esa_ai).
