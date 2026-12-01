#!/usr/bin/env python3
"""Check the December source update and its bidirectional reading paths.

python source/check_december_navigation.py --report verification/december_navigation.json
Optional: --baseline /path/to/pinned-v13.6-site --browser /path/to/chromium
Use --static-only when a Playwright Chromium runtime is unavailable.
"""
from __future__ import annotations

import argparse
import collections
import functools
import http.server
import json
import shutil
import threading
from pathlib import Path
from urllib.parse import quote, unquote, urljoin, urlsplit

from check_book_navigation import QuietHandler, browser_audit, static_audit

SOURCE_RELATIONS = {
    'SOURCE_RECOMMENDED_FOR_CHAPTER': 'reading',
    'SOURCE_COMPARISON': 'comparison',
    'SOURCE_RECOMMENDS_READING': 'reading',
    'SOURCE_REUSES_REPORTED_CASE': 'dependency',
    'SOURCE_REUSES_DATASET': 'dependency',
    'SOURCE_SHARED_REPORTING': 'dependency',
    'SOURCE_EXTENDS_DISCUSSION': 'dependency',
    'SOURCE_UPDATES_REPORTING': 'dependency',
}


def load_inputs(root):
    config = json.loads((root / 'source/site_config.json').read_text())
    review = json.loads((root / config['december_review_json']).read_text())
    payload = json.loads((root / config['payload_json']).read_text())
    return config, review, payload


def source_audit(root, baseline, failures):
    config, review, payload = load_inputs(root)
    nodes = payload['nodes']
    by = {n['id']: n for n in nodes}
    added = review.get('added', [])
    added_ids = {item['id'] for item in added}
    counts = collections.Counter()
    checked = []

    def require(condition, name):
        (checked if condition else failures).append(name)

    require(len(by) == len(nodes), 'Graph IDs are unique')
    require(len(added_ids) == len(added), 'Added review IDs are unique')
    require(str(config['site_version']) == str(review['release']), 'Review and site releases agree')
    endpoints = []
    adjacency = collections.defaultdict(list)
    for edge in payload['edges']:
        sid = nodes[edge['source']]['id']
        tid = nodes[edge['target']]['id']
        endpoints.append((sid, tid, edge))
        adjacency[sid].append((tid, edge))
    signatures = {(s, t, e['relation'], e.get('attributes', {}).get('rationale', ''))
                  for s, t, e in endpoints}
    for relation in review.get('relations_added', []):
        expected = (relation['source'], relation['target'], relation['relation'], relation.get('rationale', ''))
        require(expected in signatures, 'Reviewed edge and rationale materialized: ' + ' → '.join(expected[:3]))
        counts['reviewed_edge_rationales'] += 1
    excluded = {item['source'] for item in payload.get('meta', {}).get('practice_links', {}).get('exclusions', [])}
    for item in added:
        sid = item['id']
        node = by.get(sid, {})
        require(bool(node) and node.get('collection') == item['collection'], sid + ' is in the reviewed collection')
        require(bool(node.get('streams')) and bool(node.get('topics')), sid + ' has stream and topic memberships')
        require(not node.get('actual') and not node.get('printed'), sid + ' does not create published-manuscript citations')
        outgoing = adjacency[sid]
        practice_links = [edge for target, edge in outgoing if edge.get('family') == 'practice']
        require(bool(practice_links) != (sid in excluded), sid + ' has one practice-review disposition')
        require(any(edge['relation'] in ('INFORMS_CHAPTER', 'SOURCE_RECOMMENDED_FOR_CHAPTER')
                    for target, edge in outgoing), sid + ' has a chapter reading path')
        for target in node.get('topics', []):
            require(any(t == target and e['relation'] == 'ADDRESSES_TOPIC' for t, e in outgoing),
                    sid + ' topic membership has its matching relationship: ' + target)
        counts['added_records_checked'] += 1
    editorial = [(s, t, e) for s, t, e in endpoints if e['relation'] in SOURCE_RELATIONS]
    for sid, tid, edge in editorial:
        require(bool(edge.get('attributes', {}).get('rationale')), edge['id'] + ' has an editorial rationale')
        if edge['relation'] == 'SOURCE_RECOMMENDED_FOR_CHAPTER':
            require(edge.get('family') == 'reading' and by[tid].get('collection') in {'B', 'N', 'R'},
                    edge['id'] + ' is a reading suggestion to an identified chapter')
        elif edge['relation'] == 'SOURCE_COMPARISON':
            require(edge.get('family') == 'comparison' and by[tid].get('collection') in {'W', 'O', 'P', 'F'},
                    edge['id'] + ' is an editorial comparison with another external source')
        else:
            require(edge.get('family') == SOURCE_RELATIONS[edge['relation']]
                    and by[tid].get('collection') in {'W', 'O', 'P', 'F'},
                    edge['id'] + ' preserves its source dependency or reading meaning')
            attributes = edge.get('attributes', {})
            if edge['relation'] == 'SOURCE_REUSES_DATASET':
                require(bool(attributes.get('source_url'))
                        and bool(attributes.get('source_locator') or attributes.get('provenance'))
                        and bool(attributes.get('dependency_scope'))
                        and attributes.get('independent_replication') is False,
                        edge['id'] + ' identifies the primary dataset citation and its dependency scope')
            elif edge['relation'] == 'SOURCE_RECOMMENDS_READING':
                require(bool(attributes.get('hyperlink_evidence')),
                        edge['id'] + ' identifies the source-published reading link')
            else:
                require(bool(attributes.get('hyperlink_evidence')) and bool(attributes.get('dependency_scope')),
                        edge['id'] + ' retains hyperlink evidence and dependency scope')
    for collection in config['collections']:
        slug = collection['slug']
        catalogue = root / 'data/catalogues' / (slug + '.json')
        if not catalogue.exists():
            continue
        data = json.loads(catalogue.read_text())
        ids = {n['id'] for n in data['records']}
        expected = {(s, t, e['relation']) for s, t, e in editorial if s in ids or t in ids}
        found = {(e['source'], e['target'], e['relation']) for e in data.get('editorial_relationships', [])}
        require(expected == found, slug + ' exports every incoming and outgoing editorial relationship')
        counts['catalogue_exports_checked'] += 1
    require(sum(n.get('collection') == 'R' for n in nodes) == 18, 'All 18 reviewed Packt/ESA chapters remain')
    require(by.get('PUB:PACKT', {}).get('kind') == 'published_book', 'Packt remains the current loop edition')
    require(by.get('PUB:V11:V05', {}).get('kind') == 'archived_book_edition', 'Self-published loop edition remains historical')
    if baseline:
        baseline_config = json.loads((baseline / 'source/site_config.json').read_text())
        previous = json.loads((baseline / baseline_config['payload_json']).read_text())
        protected = [n for n in previous['nodes'] if n.get('collection') in {'B', 'N', 'R'}
                     or n.get('kind') in {'published_book', 'archived_book_edition', 'book_mission', 'book_appendix'}]
        for node in protected:
            require(node == by.get(node['id']), 'Book source unchanged: ' + node['id'])
        counts['unchanged_book_nodes'] = len(protected)
        for filename in ('source/ndse2_book.json', 'source/book_publications.json', 'source/book_chapter_review.json',
                         'UPDATE_v13_6_20261123.html', 'verification/book_release.json'):
            require((root / filename).read_bytes() == (baseline / filename).read_bytes(),
                    'Historical book artifact unchanged: ' + filename)
    return {'passed_checks': len(checked), **counts}


def source_browser_audit(root, executable, failures):
    from playwright.sync_api import sync_playwright

    config, review, payload = load_inputs(root)
    by = {n['id']: n for n in payload['nodes']}
    collections_by_code = {c['code']: c for c in config['collections']}
    additions = review.get('added', [])
    counts = collections.Counter()
    checked = []

    def require(condition, name):
        if not condition:
            raise AssertionError(name)
        checked.append(name)

    def record_route(sid):
        return '/catalogues/' + collections_by_code[by[sid]['collection']]['slug'] + '.html#' + quote(sid, safe='')

    # One real browser round trip for each source collection and target class;
    # static checks above verify all graph relationships and exported endpoints.
    samples = {}
    for edge in review.get('relations_added', []):
        sid, tid = edge['source'], edge['target']
        if sid not in by or tid not in by or by[sid].get('collection') not in {'W', 'P'}:
            continue
        target_class = by[tid].get('collection')
        if edge['relation'] in SOURCE_RELATIONS:
            samples.setdefault((by[sid]['collection'], edge['relation'], target_class), edge)
        elif edge.get('family') == 'practice':
            samples.setdefault((by[sid]['collection'], 'practice', target_class), edge)
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(QuietHandler, directory=root))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    origin = f'http://127.0.0.1:{server.server_port}'
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=executable or shutil.which('chromium') or None,
                                         args=['--no-sandbox', '--disable-dev-shm-usage'])
            version = browser.version
            for scripts in (False, True):
                context = browser.new_context(java_script_enabled=scripts, viewport={'width': 1280, 'height': 960})
                page = context.new_page()
                page.set_default_timeout(10000)
                page.on('pageerror', lambda e: failures.append('JavaScript: ' + str(e)))
                page.on('response', lambda r: failures.append(f'HTTP {r.status}: {r.url}') if
                        r.url.startswith(origin + '/') and r.status >= 400 else None)
                for code in ('W', 'P'):
                    subset = [item for item in additions if item['collection'] == code]
                    if not subset:
                        continue
                    page.goto(origin + record_route(subset[0]['id']))
                    for item in subset:
                        record = page.locator('[data-record][id="' + item['id'] + '"]')
                        require(record.count() == 1, item['id'] + ' is accessible with JavaScript ' + str(scripts))
                        require(by[item['id']]['label'] in record.locator('h2').inner_text(), item['id'] + ' shows the current title')
                        counts['source_record_presence_checks'] += 1
                    if scripts:
                        search = page.locator('input[name="q"]')
                        search.fill(subset[-1]['id'])
                        page.wait_for_timeout(200)
                        require(page.locator('[data-record]:visible').count() == 1, code + ' filter isolates a newly added record')
                        search.fill('')
                        counts['new_record_search_filters'] += 1
                for key, edge in samples.items():
                    sid, tid = edge['source'], edge['target']
                    page.goto(origin + record_route(sid))
                    record = page.locator('[data-record][id="' + sid + '"]')
                    target_path = record_route(tid)
                    links = record.locator('a')
                    link = next((links.nth(i) for i in range(links.count())
                                 if urlsplit(urljoin(page.url, links.nth(i).get_attribute('href') or '')).path
                                 + '#' + urlsplit(urljoin(page.url, links.nth(i).get_attribute('href') or '')).fragment == target_path), None)
                    require(link is not None, sid + ' links to ' + tid)
                    if not link.is_visible():
                        link.evaluate("el => { for (let p = el.parentElement; p; p = p.parentElement) if (p.tagName === 'DETAILS') p.open = true; }")
                    link.click()
                    page.wait_for_url(origin + target_path)
                    target = page.locator('[data-record][id="' + tid + '"]')
                    require(target.count() == 1, tid + ' resolves to its exact source or chapter')
                    backlinks = target.locator('a')
                    require(any(unquote(urlsplit(urljoin(page.url, backlinks.nth(i).get_attribute('href') or '')).fragment) == sid
                                for i in range(backlinks.count())), tid + ' links back to ' + sid)
                    counts['bidirectional_reading_routes'] += 1
                if scripts:
                    for code in ('W', 'P'):
                        subset = [item for item in additions if item['collection'] == code]
                        if not subset:
                            continue
                        sid = subset[0]['id']
                        page.goto(origin + '/swe_knowledge_graph.html?collection=' + code + '&node=' + quote(sid, safe=''))
                        page.wait_for_function('id => window.atlasDiagnostics?.().selected === id', arg=sid)
                        diagnostic = page.evaluate('atlasDiagnostics()')
                        require(sid in diagnostic['visibleNodeIDs'], sid + ' is visible and selected in the graph')
                        counts['new_record_graph_routes'] += 1
                    page.goto(origin + '/' + config['release_notes'])
                    page.set_viewport_size({'width': 390, 'height': 844})
                    require(page.evaluate('document.documentElement.scrollWidth <= innerWidth + 2'), 'Current release notes fit a mobile viewport')
                context.close()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
    return {'browser': version, 'passed_checks': len(checked), **counts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--baseline', type=Path)
    parser.add_argument('--report', type=Path)
    parser.add_argument('--browser')
    parser.add_argument('--static-only', action='store_true')
    args = parser.parse_args()
    root = args.site.resolve()
    failures = []
    result = {'static': static_audit(root, failures),
              'source_revision': source_audit(root, args.baseline.resolve() if args.baseline else None, failures)}
    if not args.static_only:
        for name, function in [('book_navigation', browser_audit), ('source_navigation', source_browser_audit)]:
            try:
                result[name] = function(root, args.browser, failures)
            except Exception as error:
                failures.append(name + ': ' + str(error))
    result.update(passed=not failures, failures=failures)
    text = json.dumps(result, indent=2, ensure_ascii=False) + '\n'
    print(text)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(text, encoding='utf-8')
    return int(bool(failures))


if __name__ == '__main__':
    raise SystemExit(main())
