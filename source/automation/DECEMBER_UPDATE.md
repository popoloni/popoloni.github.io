# Reproduce the December 2026 source release

This named migration combines the W and P source reviews with an explicit practice and chapter relationship review. Its input is `source/december_review.json`. It performs no network retrieval, infers no new findings and does not publish the site.

## Inputs

- Clean v13.6 repository commit `02ec3faa823ddc4091ac50384a6f1984c938c8b2`.
- The December review, current `update_december.py`, renderer and navigation checks from this package.
- Python 3.10 or later. Rendering and graph migration use the standard library.
- Browser verification additionally requires Playwright for Python and Chromium. Static validation can be run with `--static-only`; that mode is not reported as browser verification.

Keep the clean baseline in a separate directory. Run from the v13.7 work copy:

```sh
python -B source/automation/update_december.py --baseline /path/to/clean-v13.6 --destination .
python -B source/build_site.py
python -B source/check_december_navigation.py --baseline /path/to/clean-v13.6 --report verification/december_navigation.json
```

The migration rejects a baseline whose canonical payload checksum differs from the review. Re-running it against the same clean baseline and review produces the same graph. It rewrites current graph exports, graph template, site configuration and the structural audit. It does not refresh empirical evidence or reconstruct subscriber-only material.

## Preservation rules

Historical node IDs, order and keyed-edge identities remain stable. Published chapter records, practice definitions, literal citation membership and bibliography flags remain unchanged. Current source corrections retain the previous field values in revision histories.

The W118 normalization issue is resolved using source version 3 while preserving its historical observation and the book's qualitative response. Practice links attached to revised annotations are rechecked and rebound with their prior attributes retained.

The review also explicitly revalidates 31 existing practice links affected by edition-membership changes in v13.6. Their exact textual or historical-occurrence basis, relation, primary flag and endpoint identities are preserved. This repairs the binding to the current source-record checksum without asserting a fresh reading of those sources.

## Evidence and relationship semantics

The review separates new publications, publication-status updates, substantive version corrections, metadata-only activity and excluded discovery candidates. Primary-text access and selected-section inspection are distinct fields.

Source-to-chapter relationships are editorial reading recommendations. Source comparisons carry a rationale. Source-authored reading links, repeated reporting and dataset reuse have separate relation types and evidence locators. A shared reporting origin is not an independent replication.

New source-to-practice classifications require an exact summary or limitation excerpt, one primary practice per classified source and an explicit component for component-evaluation relations. Contextual sources without a defensible operational mapping retain a documented exclusion. All source records remain accessible through themes, topics and chapter reading paths.

## Deliverable verification

The delivery includes a deterministic clean rebuild, current browser checks, graph/export consistency checks and an actual ZIP reconstruction check. The latter extracts the published baseline and overlays only the delta files, then checks every resulting byte against the complete archive. No baseline file is deleted.

Verification reports identify their own scope; previous-release reports remain historical. Rebuilding the graph rewrites the structural audit. A new approved package requires rerunning navigation and packaging checks, then refreshing `SHA256SUMS.txt`.
