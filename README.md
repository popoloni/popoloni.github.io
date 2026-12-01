# Knowledge Atlas for AI and Software Engineering

An independent, source-traceable map of research and practitioner writing about AI-assisted software development, by **Enrico Papalini**. The graph and static catalogues connect publications, topics, engineering practices and book chapters while retaining their evidence limits.

**[Open the published atlas](https://popoloni.github.io/swe_knowledge_graph.html)** · **[Local atlas](swe_knowledge_graph.html)** · **[Catalogues](catalogues/index.html)** · **[NDSE2 · published second edition](catalogues/ndse2.html)** · **[Downloads](downloads.html)** · **[Update notes](UPDATE_v13_7_1_20261201.html)**

## The starting collection

The foundation is **[The SE & AI Annotated Bibliography](https://www.sepolimi.com/p/se-ai-annotated-bibliography)**, curated by **Alfonso Fuggetta, Damian Andrew Tamburri and Alessandro Margara**, **Software Engineering @ PoliMi**. Its original 8 October 2026 snapshot contains 193 works. The original classification and annotations are the curators’ contribution. This independent atlas and its editorial extensions do not imply institutional endorsement.

The atlas opens with the current **255-record PoliMi collection**. Additional collections, context and relationship controls are available through the interface. Retained source IDs remain stable. Retired edition identifiers have explicit replacement routes. The [current release notes](UPDATE_v13_7_1_20261201.html) identify additions, corrections, publication status, and the depth of primary-source checks.

## Current catalogues

| ID | Collection | Records |
|---|---|---:|
| W | [SE@PoliMi bibliography](catalogues/polimi.html) | 255 |
| O | [Addy Osmani](catalogues/osmani.html) | 62 |
| P | [The Pragmatic Engineer](catalogues/pragmatic-engineer.html) | 131 |
| F | [Martin Fowler’s website](catalogues/fowler.html) | 41 |
| B | [Earlier Non-Deterministic books](catalogues/books.html) | 101 |
| N | [NDSE2 · Published second edition](catalogues/ndse2.html) | 13 |
| R | [Packt and ESA chapters](catalogues/reviewed-chapters.html) | 18 |
| PAT | [Software Engineering Practices](catalogues/practices.html) | 84 |

Also browse **[9 streams](catalogues/streams.html)**, **[37 topics](catalogues/topics.html)**, **[7 published books](catalogues/volumes.html)**, **[13 NDSE2 chapter guides](catalogues/chapters.html)**, **[84 practice descriptors](catalogues/practices.html)** and **[67 historical occurrences](catalogues/occurrences.html)**. Static entries work without JavaScript; optional filters improve navigation.

## Published NDSE2 second edition

Publication status as recorded: Published — author-confirmed 2026-10-18. Source edition version: 13.7.1. ISBN and first-publication date are displayed only if supplied in the edition metadata.

The **13 chapter records** contain concise English summaries, Italian titles, learning goals, outlines and source links. Literal citations from the English and Italian chapter files are distinguished from bibliography membership, the identifier index and broader editorial reading mappings. The full manuscripts are not included in the website.

[Read the chapter guides](catalogues/ndse2.html) · [Edition and extraction provenance](source/ndse2_book.json) · [Source-review audit](source/december_review.json)

## Reviewed book chapters

[Browse the 18 Packt and ESA chapter records](catalogues/reviewed-chapters.html). Each record identifies its parent volume and topics. Related-reading links explain the connection between chapters. The [edition review](source/book_chapter_review.json) records the sources used. The Packt publication is the sole current loop-engineering edition. Retired identifiers resolve through explicit replacement routes; the old edition is absent from current records and graph exports. The [edition correction review](source/edition_correction_review.json) records the removal, replacement mappings and ESA verification.

## Book editions and destinations

The [publication registry](source/book_publications.json) keeps series and individual-book destinations together with the paths, descriptions and original dimensions of the supplied artwork in `assets/books/`. This presentation overlay is retained during future article and manuscript rebuilds; bibliographic titles, ISBNs and chapter citations remain in their own source metadata.

To render the current edition records and artwork, run from the site root:

```sh
python source/build_site.py
```

The renderer uses the current graph and publication registry. The [publication update guide](source/PUBLICATION_UPDATES.md) documents the historical six-volume adapter for the earlier snapshot.

## Authorship and evidence

The Fowler collection credits each article’s actual author and acknowledges **Birgitta Böckeler** as contributor and editor of [Exploring Generative AI](https://martinfowler.com/articles/exploring-gen-ai.html). Its adjacent website additions are labelled separately. The Pragmatic Engineer catalogue preserves guest and interview roles. Collection membership does not establish peer review, causal support or independent replication.

## About Enrico Papalini

<img src="assets/enrico-papalini.jpg" alt="Enrico Papalini — author photograph" width="140">

Enrico Papalini is a software engineering leader and author based in Milan, Italy. With more than 25 years in software engineering and 15 in people management, his work focuses on AI-assisted development, intelligent automation and dependable financial-market systems. His career includes leadership roles at Euronext Securities, London Stock Exchange Group and Borsa Italiana. He writes the Non-Deterministic series and created this independent knowledge atlas.

Photo and biography are adapted from author-supplied publication materials, with the original source retained in [Photo provenance](source/author_provenance.json). [About the project](about.html) · [GitHub](https://github.com/popoloni). This project expresses the author’s views, not those of his employers or cited institutions.

## Publish or update the static site

Copy the package contents to the configured Pages publishing folder, preserving relative paths and `.nojekyll`. The homepage is `index.html`; the interactive atlas remains `swe_knowledge_graph.html`. A `knowledge-atlas.html` entrypoint is also supplied. A delta package contains only files to add or overwrite and is applied to the existing site using the same relative paths.

No server application, API key, framework or CDN is required. See [DEPLOYMENT.md](DEPLOYMENT.md) for local preview and the complete update procedure.

## Rebuild Atlas v13.7.1

[AGGIORNARE_v13_7_1.md](AGGIORNARE_v13_7_1.md) explains how to apply the complete package or the cumulative delta from **v13.6**. Both include the December source update and this edition correction.

Run the reviewed migrations from the complete package root against a clean copy of the pinned v13.6 baseline:

```sh
python -B source/automation/update_december.py --baseline /path/to/clean-v13.6 --destination .
python -B source/automation/update_edition_1371.py --destination .
python -B source/build_site.py
python -B source/check_1371_navigation.py --baseline /path/to/clean-v13.6 --report verification/edition_1371_navigation.json
```

The December migration materializes the reviewed research and practitioner additions. The edition correction then removes the superseded loop edition, redirects retired reading routes to the reviewed Packt destinations and verifies ESA's published-book record. Historical citations are not relabelled as literal Packt citations. Python Playwright and Chromium are required for browser checks; `--browser /path/to/chromium` selects an explicit executable.

Review [the current verification record](verification/edition_1371_release.json) and [the edition decisions](source/edition_correction_review.json) before publication. Frozen reports for earlier releases describe those releases only.

## Routine future updates

Use `python source/automation/atlas_cli.py` with the sequence **prepare → discover → build → check → package** for routine O/P/F source updates. `prepare` requires the exact full ZIP confirmed as the currently published site and freezes its SHA-256. Complete the generated `review.json` after checking discovered source candidates, then build from those reviewed inputs. Book metadata remains unchanged unless a reviewed manuscript revision is supplied explicitly.

For a SEPolimi W-collection update, use the explicit reviewed migration described in [POLIMI_UPDATE.txt](source/automation/POLIMI_UPDATE.txt). It preserves the original W IDs and historical keyed edges while adding reviewed records and current classifications; routine O/P/F discovery does not update W records.

Source-to-practice classifications use the separate edge-only review in [PRACTICE_LINKS_UPDATE.txt](source/automation/PRACTICE_LINKS_UPDATE.txt). Its retained-annotation evidence, rationale and review disposition are explicit for every source. [Explore the classification](catalogues/practice-map.html) or [download the relationships](data/practice_links.json). The relationships do not modify source text, practice guidance or manuscript citations.

`check` performs independent structural verification, real-browser checks and repeatable rebuilds. `package` creates the full archive and a delta containing only file additions or overwrites, and proves that baseline plus delta equals the full package. Neither command publishes to GitHub. [Commands, dependencies and book-update steps](DEPLOYMENT.md).

**Graph v13.7.1 · 2026-12-01**. **Website v13.7.1 · 2026-12-01**. The current graph contains **2,030 nodes**, **15,463 keyed relationships** and **334 relation types**. Retained earlier graph exports remain labelled as historical.

[Credits and boundaries](attribution.html) · [Validation report](verification/report.html)
