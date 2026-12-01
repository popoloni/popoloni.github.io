#!/usr/bin/env python3
"""Rebuild the reviewed December 2026 source update on the exact v13.6 graph.

This operation is offline and deterministic. It consumes an explicit review,
keeps published-book citation membership intact, and records previous values
when a current annotation or classification is revised.
"""
from __future__ import annotations

import argparse
import collections
import copy
import hashlib
import json
import re
from pathlib import Path

from atlas_graph import (payload_sha256, validate_payload, export_raw,
                         write_graphml, canonical_url)
from polimi_migration import render_polimi_atlas

SOURCE_COLLECTIONS = ('W', 'O', 'P', 'F', 'B', 'N')
MIRRORS = {'label': 'label', 'summary': 'contribution', 'limitation': 'limitation',
           'url': 'source', 'authors': 'authors', 'year': 'year'}
PRACTICE_RELATIONS = {'INFORMS_PRACTICE', 'CAUTIONS_PRACTICE',
                      'ILLUSTRATES_PRACTICE', 'EVALUATES_PRACTICE', 'DOCUMENTS_PRACTICE'}
PRACTICE_SCOPES = {'INFORMS_PRACTICE': 'thematic', 'CAUTIONS_PRACTICE': 'boundary',
                  'ILLUSTRATES_PRACTICE': 'reported_application',
                  'EVALUATES_PRACTICE': 'component_evaluation', 'DOCUMENTS_PRACTICE': 'historical_documentation'}


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')


def refresh_current_shell(text, count, release, date):
    """Refresh current UI wording without rewriting historical payload values."""
    match = re.search(r'<script id="graph-data" type="application/json">.*?</script>', text, re.S)
    if not match:
        raise ValueError('Missing graph-data block')
    embedded = match.group(0)
    text = text[:match.start()] + '<!--DECEMBER_GRAPH_DATA-->' + text[match.end():]
    replacements = [
        (r'Updated to \d+ research records; starts with Polimi sources only\.',
         f'Updated to {count} research records; starts with Polimi sources only.'),
        (r'193 original works · \d+ in the updated collection',
         f'193 original works · {count} in the updated collection'),
        (r'Reset to the \d+ research documents', f'Reset to the {count} research documents'),
        (r'Updated Polimi view restored: W001–W\d+\.', f'Updated Polimi view restored: W001–W{count:03}.'),
        (r'<strong>\d+ Polimi W-series documents</strong>', f'<strong>{count} Polimi W-series documents</strong>'),
        (r'current \d+-document W-collection view', f'current {count}-document W-collection view'),
        (r'<p>Release v[\d.]+, .*?</p>',
         f'<p>Release v{release}, {date}. Thirty new source records and eight research revisions are connected '
         'through topics, practices and chapter reading paths. The current book catalogue retains Packt and ESA; '
         'the self-published loop edition remains historical.</p>')]
    for pattern, replacement in replacements:
        text = re.sub(pattern, replacement, text)
    return text.replace('<!--DECEMBER_GRAPH_DATA-->', embedded, 1)


def migrate(baseline, review):
    validate_payload(baseline)
    if payload_sha256(baseline) != review['baseline']['payload_sha256']:
        raise ValueError('This review requires the pinned v13.6 payload; use a clean baseline.')
    ops = review['operations']
    digest = payload_sha256(ops)
    release, date = review['release'], review['review_date']
    D = copy.deepcopy(baseline)
    by = {n['id']: n for n in D['nodes']}
    indexes = {n['id']: i for i, n in enumerate(D['nodes'])}
    changed_nodes, changed_edges, changes = set(), [], []
    added_ids = []

    def change(n, key, value, reason, attribute=False):
        target = n['attributes'] if attribute else n
        if target.get(key) == value and key in target:
            return
        n['attributes'].setdefault('atlas_revision_history', []).append({
            'release': release, 'date': date, 'reason': reason,
            'field': ('attributes.' if attribute else '') + key,
            'previous_present': key in target, 'previous': copy.deepcopy(target.get(key))})
        target[key] = copy.deepcopy(value)
        changed_nodes.add(n['id'])
        changes.append({'id': n['id'], 'field': ('attributes.' if attribute else '') + key,
                        'reason': reason})

    for topic in ops['topics']:
        if topic['id'] in by:
            raise ValueError('New topic already exists: ' + topic['id'])
        n = dict(id=topic['id'], label=topic['label'], kind='topic', collection=None,
                 category='topics', streams=[], topics=[], mapped=[], actual=[], volumes=[],
                 printed=False, summary=topic['definition'], limitation='', url='', authors='', year='',
                 attributes={'label': topic['label'], 'kind': 'topic', 'definition': topic['definition'],
                             'semantic_boundary': topic.get('semantic_boundary', ''),
                             'provenance': 'source/december_review.json'})
        indexes[n['id']] = len(D['nodes'])
        D['nodes'].append(n)
        by[n['id']] = n
        D['topics'].append({'id': n['id'], 'label': n['label']})
        added_ids.append(n['id'])

    for code in ('W', 'P'):
        start = max(int(n['id'][1:]) for n in baseline['nodes'] if n.get('collection') == code)
        found = [n['id'] for n in ops['additions'] if n['collection'] == code]
        if found != [f'{code}{start + i + 1:03}' for i in range(len(found))]:
            raise ValueError('New source IDs must append in reviewed order: ' + code)
    for supplied in ops['additions']:
        n = copy.deepcopy(supplied)
        if n['id'] in by or n['collection'] not in ('W', 'P'):
            raise ValueError('Duplicate or unsupported addition: ' + n['id'])
        if n['actual'] or n['printed'] or n['volumes']:
            raise ValueError('A source addition cannot claim a published-book citation')
        for field in ('label', 'summary', 'limitation', 'url', 'authors', 'year'):
            if not isinstance(n[field], str) or not n[field].strip():
                raise ValueError('Incomplete addition: ' + n['id'] + '.' + field)
        ev = n['attributes']['evidence_review']
        if ev.get('reviewed_on') != date or ev.get('access') not in ('full_public', 'restricted_preview', 'metadata_only') or not ev.get('scope'):
            raise ValueError('Explicit dated evidence scope required: ' + n['id'])
        for field, attr in MIRRORS.items():
            n['attributes'][attr] = n[field]
        n['attributes'].update(summary=n['summary'], atlas_added_release=release, atlas_added_date=date,
            manuscript_citation_status='COMPANION_READING_ABSENT_FROM_CURRENT_BOOK',
            ndse2_actual_chapters_json='[]', ndse2_in_bibliography=False)
        indexes[n['id']] = len(D['nodes'])
        D['nodes'].append(n)
        by[n['id']] = n
        added_ids.append(n['id'])

    for revision in ops['revisions']:
        n = by[revision['id']]
        if n['collection'] != 'W':
            raise ValueError('Substantive source revisions must be explicitly reviewed W records')
        if set(revision['patch']) - set(MIRRORS):
            raise ValueError('Protected source field in revision')
        for field, value in revision['patch'].items():
            change(n, field, value, revision['reason'])
            change(n, MIRRORS[field], value, revision['reason'], True)
            if field == 'summary':
                change(n, 'summary', value, revision['reason'], True)
        for field, value in revision['attributes_patch'].items():
            if field.startswith('ndse2_') or field in ('atlas_revision_history', 'atlas_editorial_revisions'):
                raise ValueError('Protected provenance field in revision')
            change(n, field, value, revision['reason'], True)
        n['attributes'].setdefault('atlas_editorial_revisions', []).append({
            'release': release, 'date': date, 'reason': revision['reason'],
            'evidence': copy.deepcopy(revision['evidence_review'])})
        changed_nodes.add(n['id'])

    issue = ops['issue_revision']
    n = by[issue['id']]
    if n['id'] != 'ISSUE:V6:W118_NORMALIZATION':
        raise ValueError('Unreviewed historical issue update')
    for k, v in issue['patch'].items():
        change(n, k, v, issue['reason'])
        if k in ('label', 'summary'):
            change(n, k, v, issue['reason'], True)
    for k, v in issue['attributes_patch'].items():
        change(n, k, v, issue['reason'], True)

    for assignment in ops['topic_assignments']:
        n, topic = by[assignment['source']], assignment['topic']
        if topic not in by or by[topic]['kind'] != 'topic':
            raise ValueError('Unknown topic in explicit classification')
        if topic not in n['topics']:
            change(n, 'topics', n['topics'] + [topic], assignment['rationale'])

    # Existing practice links are bound to an exact source annotation. Rebind
    # only touched records, preserving the previous record hash and rationale.
    for e in D['edges']:
        if e['family'] != 'practice':
            continue
        n = D['nodes'][e['source']]
        if n['id'] not in changed_nodes and n['id'] not in ops.get('practice_revalidation_sources', []):
            continue
        a = e['attributes']
        prior = copy.deepcopy(a)
        if n['id'] == 'W118':
            a['rationale'] = ('The corrected immediate quiz result supports preserving independent conceptual '
                'assessment during AI-assisted learning. It does not measure delayed retention or long-run '
                'professional skill; version 3 resolves the earlier numerical discrepancy.')
            a['basis'] = {'field': 'limitation', 'excerpt': n['limitation']}
        elif e['relation'] != 'DOCUMENTS_PRACTICE' and a['basis']['excerpt'] not in n[a['basis']['field']]:
            a['basis'] = {'field': a['basis']['field'], 'excerpt': n[a['basis']['field']]}
        if e['relation'] != 'DOCUMENTS_PRACTICE' and a['basis']['excerpt'] not in n[a['basis']['field']]:
            raise ValueError('Invalid revalidated practice basis: ' + n['id'])
        a.setdefault('atlas_edge_revision_history', []).append({'release': release, 'date': date,
            'reason': ('Rebind after v13.6 edition-membership-only changes; exact source basis and practice definition remain unchanged.'
                       if n['id'] in ops.get('practice_revalidation_sources', []) else
                       'Recheck the retained practice interpretation against the current source annotation.'),
            'previous_attributes': prior})
        a.update(source_record_sha256=payload_sha256(n), last_revalidated_on=date,
            revalidation_path='source/december_review.json',
            revalidation_scope='Current source annotation and retained practice definition; source access scope is recorded separately.')
        changed_edges.append(e['id'])

    old_triplets = {(D['nodes'][e['source']]['id'], D['nodes'][e['target']]['id'], e['relation']) for e in D['edges']}
    family_map = {r['id']: r['family'] for r in D['relations']}
    families = {f['id'] for f in D['edgeFamilies']}
    new_edges = []
    for ordinal, supplied in enumerate(ops['edges']):
        src, dst, rel, fam = (supplied[k] for k in ('source', 'target', 'relation', 'family'))
        if src not in by or dst not in by or fam not in families or fam == 'actual' or rel.startswith(('CITED_', 'NDSE2_')):
            raise ValueError('Invalid or citation-claiming editorial relationship: ' + str(supplied))
        if (src, dst, rel) in old_triplets:
            raise ValueError('Duplicate semantic relationship: ' + str((src, dst, rel)))
        if rel in family_map and family_map[rel] != fam:
            raise ValueError('A relation cannot change family: ' + rel)
        a = copy.deepcopy(supplied.get('attributes', {}))
        a.update(relation=rel, rationale=supplied['rationale'], reviewed_on=date,
            provenance='source/december_review.json', review_digest=digest,
            literal_book_citation=False, empirical_validation=False)
        if not a['rationale'].strip():
            raise ValueError('Empty relationship rationale')
        if fam == 'practice':
            if rel not in PRACTICE_RELATIONS or by[dst]['collection'] != 'PAT' or by[src]['collection'] not in SOURCE_COLLECTIONS:
                raise ValueError('Invalid practice endpoints or relation')
            b = a['basis']
            if b['field'] not in ('summary', 'limitation') or not b['excerpt'] or b['excerpt'] not in by[src][b['field']]:
                raise ValueError('Practice evidence must match the source annotation: ' + src + ' -> ' + dst)
            if type(a.get('primary')) is not bool:
                raise ValueError('Explicit primary practice flag required')
            if a.get('scope') != PRACTICE_SCOPES[rel]:
                raise ValueError('Practice scope differs from the established relationship vocabulary')
            if rel == 'EVALUATES_PRACTICE' and not a.get('evaluated_component'):
                raise ValueError('Component evaluation must identify its evaluated component')
            a.update(source_record_sha256=payload_sha256(by[src]), practice_record_sha256=payload_sha256(by[dst]),
                review_path='source/december_review.json', practice_effectiveness_claim=False,
                semantics='Editorial classification, not evidence of effectiveness or a literal book citation.')
        eid = f'dec2026_{digest[:12]}_{ordinal:05}'
        D['edges'].append(dict(id=eid, source=indexes[src], target=indexes[dst],
            key=f'DEC2026:{digest[:12]}:{ordinal:05}:{rel}', relation=rel, family=fam, attributes=a))
        new_edges.append(eid)
        family_map[rel] = fam
        old_triplets.add((src, dst, rel))

    for n in ops['additions']:
        for field, records in [('streams', 'themes'), ('topics', 'topics'), ('mapped', 'chapters')]:
            if not set(n[field]).issubset({x['id'] for x in D[records]}):
                raise ValueError('Unknown group in source ' + n['id'])
        expected = [(s, 'PRIMARY_STREAM' if i == 0 else 'SECONDARY_STREAM') for i, s in enumerate(n['streams'])]
        expected += [(t, 'ADDRESSES_TOPIC') for t in n['topics']]
        expected += [(c, 'INFORMS_CHAPTER') for c in n['mapped']]
        if any((n['id'], target, rel) not in old_triplets for target, rel in expected):
            raise ValueError('Display groups lack explicit graph relationships: ' + n['id'])
    identities = collections.defaultdict(list)
    for n in D['nodes']:
        if n.get('collection') in ('W', 'O', 'P', 'F') and n['url']:
            identity = re.sub(r'(?<=\d)v\d+$', '', canonical_url(n['url']))
            identities[identity].append(n['id'])
    for ids in identities.values():
        if len(ids) > 1 and set(ids).intersection(added_ids):
            raise ValueError('New canonical source duplicates existing source: ' + ', '.join(ids))

    meta = D['meta']
    meta.pop('graphSha256', None)
    meta.setdefault('atlas_metadata_history', []).append({
        'release_before_update': baseline['meta']['edition'], 'date_before_update': baseline['meta']['date'],
        'graphAttributes': copy.deepcopy(baseline['meta']['graphAttributes']),
        'polimi_update': copy.deepcopy(baseline['meta']['polimi_update']),
        'practice_links': {k: copy.deepcopy(v) for k, v in baseline['meta']['practice_links'].items() if k != 'exclusions'}})
    count_rel = collections.Counter(e['relation'] for e in D['edges'])
    old_rels = {r['id'] for r in D['relations']}
    D['relations'] = [{**r, 'count': count_rel[r['id']]} for r in D['relations']] + [
        {'id': r, 'label': r.replace('_', ' ').title(), 'family': family_map[r], 'count': count_rel[r]}
        for r in sorted(set(count_rel) - old_rels)]
    count_fam = collections.Counter(e['family'] for e in D['edges'])
    D['edgeFamilies'] = [{**f, 'count': count_fam[f['id']]} for f in D['edgeFamilies']]
    count_group = collections.Counter(n['category'] for n in D['nodes'] if not n['collection'])
    D['nodeGroups'] = [{**g, 'count': count_group[g['id']]} for g in D['nodeGroups']]
    meta.update(edition='v' + release, date=date, nodeCount=len(D['nodes']), edgeCount=len(D['edges']),
                relationCount=len(D['relations']), graphFile='knowledge_graph_current.graphml')
    meta['polimi_update'] = copy.deepcopy(review['polimi_update'])
    meta['december_update'] = {'release': release, 'date': date, 'review_path': 'source/december_review.json',
        'baseline_commit': review['baseline']['commit'], 'added_ids': [n['id'] for n in ops['additions']],
        'revised_source_ids': [n['id'] for n in ops['revisions']], 'topics_added': [t['id'] for t in ops['topics']],
        'metadata_activity_only': [r['id'] for r in review['metadata_activity']], 'review_digest': digest}
    meta['practice_links']['exclusions'].extend(copy.deepcopy(ops['practice_exclusions']))
    cov = practice_coverage(D)
    meta['practice_links'].update(release=release, reviewed_on=date, review_path='source/december_review.json', coverage=cov,
        delta_review={'date': date, 'new_sources': len(ops['additions']), 'revised_sources': len(ops['revisions']),
            'revalidated_edge_count': len(changed_edges), 'scope': 'Incremental review; earlier classifications retain their recorded scope.'})
    counts = dict(collections.Counter(n['collection'] for n in D['nodes'] if n['collection']))
    meta['graphAttributes'].update(portable_atlas_release='v' + release, portable_atlas_snapshot_date=date,
        polimi_records=counts['W'], orosz_articles=counts['P'], source_update_review='source/december_review.json',
        practice_link_count=cov['link_count'], practice_classified_source_count=cov['mapped_source_count'],
        practice_reviewed_source_count=cov['reviewed_source_count'], practice_excluded_source_count=cov['excluded_source_count'])
    meta.setdefault('notes', []).append('December 2026: 26 new PoliMi records, 8 source revisions and 4 new Pragmatic Engineer articles; chapter reading suggestions and source comparisons retain explicit evidence scopes.')
    meta.setdefault('automation_updates', []).append({'kind': 'atlas_december_update/1', 'release': release,
        'date': date, 'baseline_payload_sha256': review['baseline']['payload_sha256'], 'review_digest': digest})
    validate_payload(D)
    for old, new in zip(baseline['nodes'], D['nodes']):
        if old['id'] != new['id'] or any(old[k] != new[k] for k in ('actual', 'printed', 'volumes')):
            raise ValueError('Historical identity or literal-book membership changed')
        if old != new and old['id'] not in changed_nodes:
            raise ValueError('Unreviewed historical node changed: ' + old['id'])
        if old['collection'] in ('B', 'N', 'R', 'PAT') and old != new:
            raise ValueError('Published chapter or practice text changed')
    for old, new in zip(baseline['edges'], D['edges']):
        if any(old[k] != new[k] for k in ('id', 'source', 'target', 'key', 'relation', 'family')):
            raise ValueError('Historical edge identity changed')
        if old != new and old['id'] not in changed_edges:
            raise ValueError('Unreviewed historical edge attributes changed')
    if baseline['meta']['fowler_attribution'] != meta['fowler_attribution']:
        raise ValueError('Fowler review date cannot be advanced by a W/P update')
    audit = {'status': 'passed', 'release': release, 'review_date': date, 'baseline_commit': review['baseline']['commit'],
        'baseline_payload_sha256': payload_sha256(baseline), 'result_payload_sha256': payload_sha256(D),
        'baseline_nodes': len(baseline['nodes']), 'baseline_edges': len(baseline['edges']),
        'nodes': len(D['nodes']), 'edges': len(D['edges']), 'topics': len(D['topics']), 'source_counts': counts,
        'added_node_ids': added_ids, 'changed_node_ids': sorted(changed_nodes), 'added_edge_count': len(new_edges),
        'revalidated_practice_edge_ids': changed_edges, 'historical_node_ids_preserved': True,
        'historical_keyed_edge_identity_preserved': True, 'published_chapter_and_practice_records_unchanged': True,
        'literal_book_citation_membership_unchanged': True, 'fowler_review_scope_unchanged': True,
        'practice_coverage': cov, 'changes': changes, 'operations_sha256': digest}
    return D, audit


def practice_coverage(D):
    by = {n['id']: n for n in D['nodes']}
    sources = {n['id'] for n in D['nodes'] if n['collection'] in SOURCE_COLLECTIONS}
    practices = {n['id'] for n in D['nodes'] if n['collection'] == 'PAT'}
    exclusions = D['meta']['practice_links']['exclusions']
    excluded = {e['source'] for e in exclusions}
    mapped, used_practices = set(), set()
    primary = collections.Counter()
    known_routes = {(D['nodes'][e['source']]['id'], D['nodes'][e['target']]['id'], e['relation']) for e in D['edges']}
    links_by_collection, relations = collections.Counter(), collections.Counter()
    for e in D['edges']:
        if e['family'] != 'practice':
            continue
        n, p, a = D['nodes'][e['source']], D['nodes'][e['target']], e['attributes']
        if n['id'] not in sources or p['id'] not in practices or e['relation'] not in PRACTICE_RELATIONS:
            raise ValueError('Invalid practice link')
        if e['relation'] == 'DOCUMENTS_PRACTICE':
            for occurrence in a['basis']['occurrence_ids']:
                if (occurrence, n['id'], 'V10_OCCURRENCE_IN_FILE') not in known_routes or (occurrence, p['id'], 'V10_DESCRIBES_RECONCILED_PRACTICE') not in known_routes:
                    raise ValueError('Broken historical practice occurrence route')
        elif a['basis']['excerpt'] not in n[a['basis']['field']]:
            raise ValueError('Stale practice basis: ' + n['id'])
        if a['source_record_sha256'] != payload_sha256(n):
            raise ValueError('Stale practice source checksum: ' + n['id'])
        if a['practice_record_sha256'] != payload_sha256(p):
            raise ValueError('Stale practice definition checksum: ' + p['id'])
        mapped.add(n['id']); used_practices.add(p['id'])
        primary[n['id']] += int(a['primary'])
        links_by_collection[n['collection']] += 1
        relations[e['relation']] += 1
    for e in exclusions:
        if e['source'] not in sources or e['basis']['excerpt'] not in by[e['source']][e['basis']['field']]:
            raise ValueError('Invalid practice exclusion')
    if mapped & excluded or sources - mapped - excluded or set(primary.values()) != {1} or practices - used_practices:
        raise ValueError('Incomplete or ambiguous practice classification')
    return {'source_count': len(sources), 'reviewed_source_count': len(mapped | excluded),
        'mapped_source_count': len(mapped), 'excluded_source_count': len(excluded),
        'eligible_source_count': len(sources - excluded), 'eligible_coverage_percent': 100,
        'practice_count': len(practices), 'link_count': sum(relations.values()),
        'source_counts': {c: sum(by[s]['collection'] == c for s in sources) for c in SOURCE_COLLECTIONS},
        'mapped_source_counts': {c: sum(by[s]['collection'] == c for s in mapped) for c in SOURCE_COLLECTIONS},
        'excluded_source_counts': {c: sum(by[s]['collection'] == c for s in excluded) for c in SOURCE_COLLECTIONS},
        'link_counts_by_source_collection': dict(sorted(links_by_collection.items())),
        'relation_counts': dict(sorted(relations.items())), 'primary_count': sum(primary.values()),
        'unclassified_sources': sorted(excluded), 'unreviewed_sources': [], 'uncovered_practices': [],
        'all_mapped_sources_have_exactly_one_primary': True}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--baseline', required=True, type=Path, help='Clean v13.6 repository root')
    ap.add_argument('--destination', required=True, type=Path, help='Work copy containing the current scripts and review')
    args = ap.parse_args()
    root = args.destination
    review = load(root / 'source/december_review.json')
    baseline = load(args.baseline / 'data/graph/atlas_payload_current.json')
    D, audit = migrate(baseline, review)
    C = load(args.baseline / 'source/site_config.json')
    C.update(site_version=review['release'], graph_version=review['release'], build_date=review['review_date'],
        graph_snapshot=review['review_date'], december_review_json='source/december_review.json',
        release_notes='UPDATE_v13_7_20261201.html', research_audit='source/december_review.json')
    C['polimi_update'] = copy.deepcopy(review['polimi_update'])
    C['pragmatic_december_update'] = copy.deepcopy(review['coverage']['pragmatic'])
    C['practice_links_audit'] = 'source/december_review.json'
    C['practice_links_update'] = {'kind': 'atlas_december_update/1', 'date': review['review_date'],
        'release': review['release'], 'release_notes': C['release_notes'], 'review_path': 'source/december_review.json',
        **audit['practice_coverage'], 'exclusions': D['meta']['practice_links']['exclusions'],
        'semantics': D['meta']['practice_links']['semantics']}
    for c in C['collections']:
        if c['code'] == 'W':
            c['description'] = ('255 research records discovered through Software Engineering @ PoliMi: the original 193-work '
                'snapshot, 36 November additions and 26 December additions. Eight existing records were updated in December. '
                'Original research authors, publication status, inspection scope and evidence limitations remain explicit. '
                'Summaries are independent Atlas annotations.')
        if c['code'] == 'P':
            c['description'] = ('131 written Pragmatic Engineer records, including four reviewed additions through 1 December 2026. '
                'Blog and Deepdives are deduplicated; Pulse, podcast and promotion exclusions remain explicit. '
                'Three new records are based on public previews, with their inspected boundaries recorded.')
    save(root / 'source/site_config.json', C)
    write_graphml(export_raw(D), root / C['graph_graphml'])
    D['meta']['graphSha256'] = hashlib.sha256((root / C['graph_graphml']).read_bytes()).hexdigest()
    audit['result_payload_sha256'] = payload_sha256(D)
    save(root / C['payload_json'], D)
    save(root / C['graph_json'], export_raw(D))
    template = (args.baseline / 'source/atlas_current.html').read_text(encoding='utf-8')
    current = render_polimi_atlas(template, D, {'release': review['release'], 'date': review['review_date']})
    current = refresh_current_shell(current, audit['source_counts']['W'], review['release'], review['review_date'])
    (root / 'source/atlas_current.html').write_text(current, encoding='utf-8')
    save(root / 'verification/december_release.json', audit)
    print(json.dumps({k: audit[k] for k in ('status', 'nodes', 'edges', 'topics', 'source_counts', 'added_edge_count')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
