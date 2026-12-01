# Aggiornare l'Atlante alla v13.7

Data della revisione: **1 dicembre 2026**.

Questa versione integra il bollettino PoliMi di dicembre e le nuove pubblicazioni scritte di The Pragmatic Engineer. Le note complete sono in [UPDATE_v13_7_20261201.html](UPDATE_v13_7_20261201.html); decisioni, fonti, limiti di accesso e motivazioni delle relazioni sono in [source/december_review.json](source/december_review.json).

## Base esatta del delta

Repository: `https://github.com/popoloni/popoloni.github.io`

Commit di partenza: `02ec3faa823ddc4091ac50384a6f1984c938c8b2`, versione **13.6**.

I 264 file tracciati di questo commit sono stati confrontati con il sito pubblico: tutti corrispondono byte per byte. Il delta si applica a questa base, mantenendo i percorsi relativi. Se nel frattempo hai modificato il repository, confronta le differenze prima di sovrascrivere i file coinvolti.

## Metodo consigliato: applicare il delta

1. Apri una copia pulita del repository alla v13.6. Controlla il commit con `git rev-parse HEAD` e le modifiche locali con `git status --short`.
2. Crea un ramo di lavoro, per esempio `git switch -c atlas-v13.7-20261201`.
3. Estrai **Knowledge_Atlas_v13_7_Delta_from_v13_6.zip** nella radice del repository, unendo le cartelle e sostituendo i file inclusi. `index.html` deve restare nella radice. Il delta non richiede cancellazioni.
4. Verifica gli hash con `sha256sum -c SHA256SUMS.txt`. Su macOS puoi usare `shasum -a 256 -c SHA256SUMS.txt`.
5. Avvia un'anteprima con `python3 -m http.server 8000` e apri `http://localhost:8000/`. Controlla le nuove schede W230–W255, P128–P131, i due nuovi temi, i collegamenti alle pratiche e le letture associate ai capitoli Packt ed ESA.
6. Esamina `git diff --stat` e `git diff`, quindi esegui commit e push con il consueto flusso di pubblicazione GitHub Pages.

I file HTML, JSON, GraphML e CSV sono già ricostruiti. Per pubblicare il pacchetto non è necessario installare dipendenze o eseguire il generatore.

## Alternativa: pacchetto completo

**Knowledge_Atlas_v13_7_Complete.zip** contiene l'intero albero del sito, senza una cartella contenitore aggiuntiva. Puoi usarlo come copia completa o confrontarlo con il repository. Tutti i percorsi della v13.6 sono conservati. Il pacchetto non contiene la cartella `.git`.

## Cosa cambia

| Collezione | Prima | Dopo | Intervento |
|---|---:|---:|---|
| PoliMi | 229 | 255 | 26 nuove schede; 8 schede esistenti aggiornate |
| The Pragmatic Engineer | 127 | 131 | 4 nuovi articoli scritti |
| Temi | 35 | 37 | Istruzioni agli agenti e loro rispetto; efficienza dell'inferenza |

Il bollettino PoliMi copre gli inserimenti dal 2 al 28 novembre. Le date delle pubblicazioni rimangono distinte dalla data di inserimento nel bollettino. Le fonti primarie e le versioni esaminate sono indicate nelle schede.

Per The Pragmatic Engineer sono stati riconciliati RSS, archivio, sitemap e metadati editoriali. Tre nuove schede sono basate sulle anteprime pubbliche e dichiarano il punto fino al quale è stato letto il testo. Quattro variazioni di metadati su articoli precedenti sono registrate nell'audit senza attribuire loro nuove conclusioni. Podcast, The Pulse e annunci restano esclusi secondo il perimetro già adottato.

Le relazioni distinguono classificazione tematica, pertinenza a una pratica, confronto editoriale, lettura consigliata per un capitolo e riuso documentato di dati o resoconti. Le letture consigliate non diventano citazioni letterali dei libri. Le 84 pratiche conservano definizioni e testo; i due nuovi studi di contesto economico hanno una motivazione esplicita per l'assenza di una classificazione operativa.

Il libro Packt rimane l'edizione corrente sui loop. ESA, NDSE2, i libri precedenti e l'edizione autopubblicata storica mantengono le rispettive identità e citazioni.

## Registri di verifica

- [Verifica della release](verification/december_release.json)
- [Navigazione, collegamenti e browser](verification/december_navigation.json)
- [Riproducibilità e pacchetti](verification/december_packaging.json)
- [Base pubblicata e corrispondenza del sito](verification/december_baseline.json)
- [Revisione editoriale indipendente](verification/december_editorial_review.json)
- [Manifest del delta](DELTA_MANIFEST_v13_7.json)

Il controllo del pacchetto ricostruisce il sito partendo dalla base e dai soli file del delta e confronta ogni file con il pacchetto completo. `SHA256SUMS.txt` contiene gli hash dei file consegnati, escluso il manifesto degli hash stesso.

Per ripetere la trasformazione dei dati e la generazione del sito, consulta [source/automation/DECEMBER_UPDATE.md](source/automation/DECEMBER_UPDATE.md).
