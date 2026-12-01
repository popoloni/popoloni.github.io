#!/usr/bin/env python3
"""Apply the reviewed v13.7.1 edition correction after the December migration.

The live knowledge graph removes the withdrawn edition. Its original evidence
is retained only in a clearly labelled, non-indexed migration ledger. Literal
citations are never redirected into supposed citations of the Packt edition.
"""
from __future__ import annotations

import argparse
import collections
import copy
import hashlib
import json
import re
from pathlib import Path

from atlas_graph import payload_sha256, validate_payload, export_raw, write_graphml
from polimi_migration import render_polimi_atlas

SOURCE_COLLECTIONS = ('W', 'O', 'P', 'F', 'B', 'N', 'R')
REVIEW_PATH = 'source/edition_correction_review.json'
LEDGER_PATH = 'data/updates/edition_retirement_v13_7_1.json'


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')


def coverage(D):
    """Check every current source, exact annotation binding and practice route."""
    by = {n['id']: n for n in D['nodes']}
    sources = {i for i, n in by.items() if n['collection'] in SOURCE_COLLECTIONS}
    practices = {i for i, n in by.items() if n['collection'] == 'PAT'}
    exclusions = D['meta']['practice_links']['exclusions']
    excluded = {e['source'] for e in exclusions}
    routes = {(D['nodes'][e['source']]['id'], D['nodes'][e['target']]['id'], e['relation']) for e in D['edges']}
    mapped, used = set(), set()
    primary, relations, by_collection = collections.Counter(), collections.Counter(), collections.Counter()
    for e in D['edges']:
        if e['family'] != 'practice':
            continue
        n, p, a = D['nodes'][e['source']], D['nodes'][e['target']], e['attributes']
        if n['id'] not in sources or p['id'] not in practices:
            raise ValueError('Invalid practice endpoints: ' + e['id'])
        if e['relation'] == 'DOCUMENTS_PRACTICE':
            for occ in a['basis']['occurrence_ids']:
                if (occ, n['id'], 'V10_OCCURRENCE_IN_FILE') not in routes or (occ, p['id'], 'V10_DESCRIBES_RECONCILED_PRACTICE') not in routes:
                    raise ValueError('Broken retained occurrence route: ' + occ)
        elif a['basis']['excerpt'] not in n[a['basis']['field']]:
            raise ValueError('Stale practice basis: ' + e['id'])
        if a['source_record_sha256'] != payload_sha256(n) or a['practice_record_sha256'] != payload_sha256(p):
            raise ValueError('Stale practice record hash: ' + e['id'])
        mapped.add(n['id']); used.add(p['id'])
        primary[n['id']] += int(a['primary'])
        relations[e['relation']] += 1
        by_collection[n['collection']] += 1
    for e in exclusions:
        if e['source'] not in sources or e['basis']['excerpt'] not in by[e['source']][e['basis']['field']]:
            raise ValueError('Invalid retained exclusion')
    if mapped & excluded or sources - mapped - excluded or set(primary.values()) != {1} or practices - used:
        raise ValueError('Incomplete practice classification: ' + str((sources - mapped - excluded, practices - used)))
    return {'source_count': len(sources), 'reviewed_source_count': len(mapped | excluded),
        'mapped_source_count': len(mapped), 'excluded_source_count': len(excluded),
        'eligible_source_count': len(sources - excluded), 'eligible_coverage_percent': 100,
        'practice_count': len(practices), 'link_count': sum(relations.values()),
        'source_counts': {c: sum(by[s]['collection'] == c for s in sources) for c in SOURCE_COLLECTIONS},
        'mapped_source_counts': {c: sum(by[s]['collection'] == c for s in mapped) for c in SOURCE_COLLECTIONS},
        'excluded_source_counts': {c: sum(by[s]['collection'] == c for s in excluded) for c in SOURCE_COLLECTIONS},
        'link_counts_by_source_collection': dict(sorted(by_collection.items())),
        'relation_counts': dict(sorted(relations.items())), 'primary_count': sum(primary.values()),
        'unclassified_sources': sorted(excluded), 'unreviewed_sources': [], 'uncovered_practices': [],
        'all_mapped_sources_have_exactly_one_primary': True}


def migrate(original, review):
    validate_payload(original)
    if payload_sha256(original) != review['input_payload_sha256']:
        raise ValueError('This correction requires the reviewed v13.7 intermediate; replay from v13.6 first.')
    D = copy.deepcopy(original)
    retired = set(review['retired_node_ids'])
    old_by = {n['id']: n for n in original['nodes']}
    if not retired.issubset(old_by) or len(retired) != 32:
        raise ValueError('Unexpected edition removal closure')
    date, release = review['date'], review['release']
    review_digest = payload_sha256(review)
    ledger = {'status': 'historical_migration_evidence_only', 'release': release,
        'date': date, 'scope': 'Withdrawn records and original values, excluded from current graph, catalogues and search. Original manuscript snapshots are not revised by this ledger.',
        'input_payload_sha256': payload_sha256(original),
        'retired_nodes': [copy.deepcopy(n) for n in original['nodes'] if n['id'] in retired],
        'retired_edges': [], 'edited_nodes_before': [], 'edited_edges_before': []}
    D['nodes'] = [n for n in D['nodes'] if n['id'] not in retired]
    by = {n['id']: n for n in D['nodes']}
    indices = {n['id']: i for i, n in enumerate(D['nodes'])}
    surviving = []
    for e in original['edges']:
        s, t = original['nodes'][e['source']]['id'], original['nodes'][e['target']]['id']
        if s in retired or t in retired:
            ledger['retired_edges'].append({**copy.deepcopy(e), 'source_id': s, 'target_id': t})
        else:
            surviving.append({**copy.deepcopy(e), 'source': indices[s], 'target': indices[t]})
    D['edges'] = surviving
    if len(ledger['retired_edges']) != review['expected_retired_edge_count']:
        raise ValueError('Edition edge removal differs from independent audit')

    changed = set()
    for patch in review['node_patches']:
        n = by[patch['id']]
        ledger['edited_nodes_before'].append(copy.deepcopy(n))
        n.update(copy.deepcopy(patch.get('fields', {})))
        n['attributes'].update(copy.deepcopy(patch.get('attributes', {})))
        for key in patch.get('remove_attributes', []):
            n['attributes'].pop(key, None)
        n['attributes']['edition_review'] = {'release': release, 'reviewed_on': date,
            'review_path': REVIEW_PATH, 'scope': patch['reason']}
        changed.add(n['id'])

    triplets = {(D['nodes'][e['source']]['id'], D['nodes'][e['target']]['id'], e['relation']): e for e in D['edges']}
    added, strengthened = [], []

    def add_edge(s, t, rel, family, attributes, ordinal):
        if s not in by or t not in by or (s, t, rel) in triplets:
            raise ValueError('Unknown or duplicate reviewed relationship: ' + str((s, t, rel)))
        eid = f'edition1371_{review_digest[:12]}_{ordinal:04}'
        attrs = {**copy.deepcopy(attributes), 'relation': rel, 'reviewed_on': date,
            'provenance': REVIEW_PATH, 'literal_book_citation': False, 'empirical_validation': False}
        if not attrs.get('rationale'):
            raise ValueError('Missing relationship rationale')
        e = dict(id=eid, key=eid, source=indices[s], target=indices[t], relation=rel, family=family, attributes=attrs)
        D['edges'].append(e); triplets[(s, t, rel)] = e; added.append(eid)
        return e

    ordinal = 0
    for supplied in review['chapter_practice_links']:
        s, t = supplied['source'], supplied['target']
        attrs = {k: copy.deepcopy(v) for k, v in supplied.items() if k not in ('source', 'target', 'existing_edge_id')}
        current = triplets.get((s, t, 'BOOK_CHAPTER_PRACTICE'))
        if current:
            ledger['edited_edges_before'].append(copy.deepcopy(current))
            current['attributes'].update(attrs)
            current['attributes'].update(provenance=REVIEW_PATH, reviewed_on=date,
                literal_book_citation=False, empirical_validation=False)
            strengthened.append(current['id'])
        else:
            add_edge(s, t, 'BOOK_CHAPTER_PRACTICE', 'mapping', attrs, ordinal)
            ordinal += 1
    for supplied in review.get('companion_reading_links', []):
        s, t = supplied['source'], supplied['target']
        if (s, t, 'BOOK_CHAPTER_COMPANION_READING') not in triplets:
            add_edge(s, t, 'BOOK_CHAPTER_COMPANION_READING', 'reading',
                {k: v for k, v in supplied.items() if k not in ('source', 'target')}, ordinal)
            ordinal += 1
    for supplied in review.get('editorial_reading_links', []):
        s, t = supplied['source'], supplied['target']
        add_edge(s, t, 'BOOK_RELATED_READING', 'reading',
            {k: v for k, v in supplied.items() if k not in ('source', 'target')}, ordinal)
        ordinal += 1

    # R chapters join the same source-practice classification as other sources.
    # The reviewed book mapping remains navigable and carries its exact locator.
    chapter_mappings = [e for e in D['edges'] if e['relation'] == 'BOOK_CHAPTER_PRACTICE']
    for e in chapter_mappings:
        n, p = D['nodes'][e['source']], D['nodes'][e['target']]
        a = e['attributes']
        if n['collection'] != 'R' or p['collection'] != 'PAT':
            raise ValueError('Unexpected chapter-practice mapping endpoint')
        attrs = {'rationale': a['rationale'], 'scope': 'thematic',
            'primary': review['primary_practices'][n['id']] == p['id'],
            'basis': {'field': 'summary', 'excerpt': n['summary']},
            'source_locator': a.get('source_locator', n['attributes'].get('source_locator', '')),
            'chapter_mapping_edge_id': e['id'], 'evidence_url': a.get('evidence_url', ''),
            'source_record_sha256': payload_sha256(n), 'practice_record_sha256': payload_sha256(p),
            'review_path': REVIEW_PATH, 'practice_effectiveness_claim': False,
            'semantics': 'Editorial chapter reading for this practice, grounded in the reviewed chapter or its author companion; no claim of empirical effectiveness or a literal citation.'}
        add_edge(n['id'], p['id'], 'INFORMS_PRACTICE', 'practice', attrs, ordinal)
        ordinal += 1

    # Retained classification claims keep their wording and basis. Only hashes
    # affected by the edition/provenance correction are rebound, with originals
    # recorded outside the live graph.
    revalidated = []
    for e in D['edges']:
        if e['family'] != 'practice' or e['id'] in added:
            continue
        s, t = D['nodes'][e['source']], D['nodes'][e['target']]
        if s['id'] not in changed and t['id'] not in changed:
            continue
        ledger['edited_edges_before'].append(copy.deepcopy(e))
        e['attributes'].update(source_record_sha256=payload_sha256(s), practice_record_sha256=payload_sha256(t),
            last_revalidated_on=date, edition_revalidation_path=REVIEW_PATH,
            edition_revalidation_scope='Source annotation and practice prose unchanged; current edition routes and provenance rechecked.')
        revalidated.append(e['id'])

    D['volumes'] = [v for v in D['volumes'] if v['id'] not in retired]
    meta = D['meta']
    meta.pop('graphSha256', None)
    meta['practice_links']['exclusions'] = [e for e in meta['practice_links']['exclusions'] if e['source'] not in retired]
    cov = coverage(D)
    meta['practice_links'].update(release=release, reviewed_on=date, review_path=REVIEW_PATH, coverage=cov,
        edition_correction={'withdrawn_edition_removed': True, 'reviewed_chapter_collection_added': 'R',
            'historical_review': 'source/december_review.json'})
    meta['practices']['historical_occurrences'] = sum(n['kind'] == 'practice_occurrence' for n in D['nodes'])
    meta['publication_navigation'].update(release=release, reviewed_on=date, audit=REVIEW_PATH)
    meta['notes'] = [s for s in meta.get('notes', []) if 'self-published source cards' not in s]
    meta['notes'].append('The current loop book is the Packt publication. Withdrawn edition records are removed from the live knowledge base; old URLs resolve to explicitly editorial replacement routes. Literal citations to the withdrawn edition remain only in the original manuscript snapshot and migration ledger.')
    meta['notes'].append('ESA first edition and its 12 chapters, 8 missions and 3 appendices were checked against the final production revision 5.6.2. The chapter collection R now participates in the source-practice classification.')
    rel_counts, family_counts = collections.Counter(e['relation'] for e in D['edges']), collections.Counter(e['family'] for e in D['edges'])
    D['relations'] = [{**r, 'count': rel_counts[r['id']]} for r in D['relations'] if rel_counts[r['id']]]
    D['edgeFamilies'] = [{**f, 'count': family_counts[f['id']]} for f in D['edgeFamilies']]
    groups = collections.Counter(n['category'] for n in D['nodes'] if not n['collection'])
    D['nodeGroups'] = [{**g, 'count': groups[g['id']]} for g in D['nodeGroups']]
    meta.update(edition='v' + release, date=date, nodeCount=len(D['nodes']), edgeCount=len(D['edges']), relationCount=len(D['relations']))
    meta['graphAttributes'].update(portable_atlas_release='v' + release, portable_atlas_snapshot_date=date,
        publication_navigation_release=release, atlas_update=release + '_20261201',
        edition_correction_review=REVIEW_PATH, practice_link_count=cov['link_count'],
        practice_classified_source_count=cov['mapped_source_count'], practice_reviewed_source_count=cov['reviewed_source_count'],
        practice_excluded_source_count=cov['excluded_source_count'])
    meta['edition_correction'] = {'release': release, 'reviewed_on': date, 'review_path': REVIEW_PATH,
        'retired_node_count': len(retired), 'retired_edge_count': len(ledger['retired_edges']),
        'esa_production_revision': '5.6.2', 'review_digest': review_digest,
        'current_loop_publication': 'PUB:PACKT', 'historical_ledger': LEDGER_PATH}
    validate_payload(D)
    for n in D['nodes']:
        if any(set(n[k]) & retired for k in ('streams', 'actual', 'mapped', 'topics', 'volumes')):
            raise ValueError('Retired ID remains in a live membership: ' + n['id'])
        if n['id'] not in changed and n != old_by[n['id']]:
            raise ValueError('Unreviewed node edit: ' + n['id'])
    # Literal edges whose endpoints survive must retain identity and attributes.
    original_literal = {e['id']: (original['nodes'][e['source']]['id'], original['nodes'][e['target']]['id'], e['relation'], e['attributes'])
        for e in original['edges'] if e['family'] == 'actual' and original['nodes'][e['source']]['id'] not in retired and original['nodes'][e['target']]['id'] not in retired}
    current_literal = {e['id']: (D['nodes'][e['source']]['id'], D['nodes'][e['target']]['id'], e['relation'], e['attributes']) for e in D['edges'] if e['family'] == 'actual'}
    if original_literal != current_literal:
        raise ValueError('Surviving literal citation evidence was altered')
    audit = {'status': 'passed', 'release': release, 'review_date': date, 'base_release': '13.6',
        'intermediate_release': '13.7', 'baseline_commit': review['baseline_commit'],
        'input_payload_sha256': payload_sha256(original), 'result_payload_sha256': payload_sha256(D),
        'nodes': len(D['nodes']), 'edges': len(D['edges']), 'relation_types': len(D['relations']),
        'topics': len(D['topics']), 'source_counts': dict(collections.Counter(n['collection'] for n in D['nodes'] if n['collection'])),
        'retired_node_ids': sorted(retired), 'retired_edge_count': len(ledger['retired_edges']),
        'added_edge_count': len(added), 'strengthened_mapping_edge_count': len(strengthened),
        'revalidated_practice_edge_count': len(revalidated), 'changed_node_ids': sorted(changed),
        'surviving_literal_citations_unchanged': True, 'old_literal_citations_relabelled_as_packt': 0,
        'practice_coverage': cov, 'historical_ledger': LEDGER_PATH, 'review_digest': review_digest}
    return D, audit, ledger


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--destination', required=True, type=Path)
    args = p.parse_args()
    root = args.destination
    review = load(root / REVIEW_PATH)
    C = load(root / 'source/site_config.json')
    D, audit, ledger = migrate(load(root / C['payload_json']), review)
    registry = load(root / 'source/book_publications.json')
    chapter_review = load(root / 'source/book_chapter_review.json')
    ledger['previous_book_publications'] = copy.deepcopy(registry)
    ledger['previous_book_chapter_review'] = copy.deepcopy(chapter_review)
    registry.update(release=review['release'], reviewed_on=review['date'], archived_books=[])
    registry['edition_correction_review'] = REVIEW_PATH
    for b in registry['books']:
        b.update(copy.deepcopy(review['registry_patches'].get(b['volume_id'], {})))
    chapter_review.update(release=review['release'], date=review['date'], edition_correction_review=REVIEW_PATH)
    for b in chapter_review['books']:
        if b['code'] == 'ESA':
            b.update(copy.deepcopy(review['esa_verification']['recommended_review_patch']))
    save(root / 'source/book_publications.json', registry)
    save(root / 'source/book_chapter_review.json', chapter_review)
    C.update(site_version=review['release'], graph_version=review['release'], build_date=review['date'],
        graph_snapshot=review['date'], edition_correction_json=REVIEW_PATH,
        release_notes='UPDATE_v13_7_1_20261201.html', publications_audit_json=REVIEW_PATH,
        practice_links_audit=REVIEW_PATH,
        bio_note='Adapted from the author-supplied biography. This is an independent author project; the views expressed do not represent Euronext or any other institution.')
    C['practice_links_update'] = {'kind': 'atlas_edition_correction/1', 'date': review['date'], 'release': review['release'],
        'release_notes': C['release_notes'], 'review_path': REVIEW_PATH, **audit['practice_coverage'],
        'exclusions': D['meta']['practice_links']['exclusions'], 'semantics': D['meta']['practice_links']['semantics']}
    for c in C['collections']:
        if c['code'] == 'B':
            c['description'] = '101 chapter and informative-file records from four earlier author volumes. The current loop book is represented by its six published Packt chapters in collection R.'
        if c['code'] == 'R':
            c['description'] = 'Six published Packt chapters and twelve published ESA chapters, with reviewed topics, cross-book reading and practice classifications. ESA provenance is checked against final production revision 5.6.2.'
    save(root / 'source/site_config.json', C)
    write_graphml(export_raw(D), root / C['graph_graphml'])
    D['meta']['graphSha256'] = hashlib.sha256((root / C['graph_graphml']).read_bytes()).hexdigest()
    audit['result_payload_sha256'] = payload_sha256(D)
    save(root / C['payload_json'], D)
    save(root / C['graph_json'], export_raw(D))
    template = (root / 'source/atlas_current.html').read_text(encoding='utf-8')
    template = render_polimi_atlas(template, D, {'release': review['release'], 'date': review['date']})
    template = re.sub(r'<p>Release v[\d.]+, .*?</p>',
        '<p>Release v13.7.1, 2026-12-01. The current loop book is the Packt publication; ESA is verified against final production revision 5.6.2. December research and practitioner additions remain connected through topics, practices and chapter reading paths.</p>', template)
    (root / 'source/atlas_current.html').write_text(template, encoding='utf-8')
    save(root / LEDGER_PATH, ledger)
    save(root / 'verification/edition_1371_release.json', audit)
    print(json.dumps({k: audit[k] for k in ('status', 'nodes', 'edges', 'source_counts', 'retired_edge_count', 'added_edge_count')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
