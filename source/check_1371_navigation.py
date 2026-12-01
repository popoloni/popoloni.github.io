#!/usr/bin/env python3
"""Validate Atlas v13.7.1, the current book editions and the cumulative v13.6 delta.

python source/check_1371_navigation.py --baseline /path/to/clean-v13.6 --report verification/edition_1371_navigation.json
Use --browser /path/to/chrome-headless-shell or --static-only.
Earlier release validators are frozen; this validator verifies the reviewed retirements explicitly.
"""
from __future__ import annotations

import argparse
import collections
import functools
import http.server
import json
import re
import shutil
import threading
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urljoin, urlsplit

from check_book_navigation import Document, QuietHandler
from check_december_navigation import SOURCE_RELATIONS, load_inputs, source_browser_audit

def static_audit(root, failures):
    # Frozen template/source snapshots are downloads, not rendered site routes.
    public = sorted(p for p in root.rglob('*.html') if p.relative_to(root).parts[0]
                    not in {'source', 'data', '.git'})
    graph = json.loads((root / 'data/graph/knowledge_graph_current.json').read_text())
    node_ids = {n['id'] for n in graph['nodes']}
    config = json.loads((root / 'source/site_config.json').read_text())
    correction = json.loads((root / config['edition_correction_json']).read_text())
    aliases = correction.get('node_aliases', {})
    fake_origin = 'http://atlas.invalid'
    docs = {}
    counts = collections.Counter()
    for page in public:
        doc = Document()
        doc.feed(page.read_text(encoding='utf-8'))
        doc.close()
        relative = page.relative_to(root).as_posix()
        docs[relative] = doc
        for tag, count in doc.ids.items():
            if count > 1:
                failures.append(f'{relative}: duplicate anchor {tag}')
    for page, doc in docs.items():
        for href in doc.links:
            target = urlsplit(urljoin(fake_origin + '/' + page, href))
            if target.scheme not in {'http', 'https'} or target.netloc != 'atlas.invalid':
                continue
            local = unquote(target.path).lstrip('/')
            dest = root / local
            if not dest.resolve().is_relative_to(root):
                failures.append(f'{page}: outside site: {href}')
                continue
            if dest.is_dir():
                dest = dest / 'index.html'
                local = dest.relative_to(root).as_posix()
            counts['local_links_and_assets'] += 1
            if not dest.is_file():
                failures.append(f'{page}: missing file: {href}')
                continue
            if local in docs and target.fragment:
                counts['local_fragments'] += 1
                if unquote(target.fragment) not in docs[local].ids:
                    failures.append(f'{page}: missing anchor: {href}')
            if local == 'swe_knowledge_graph.html':
                for node_id in parse_qs(target.query).get('node', []):
                    counts['graph_node_links'] += 1
                    if node_id in aliases:
                        counts['retired_graph_routes'] += 1
                    if node_id not in node_ids and aliases.get(node_id) not in node_ids:
                        failures.append(f'{page}: unknown graph node: {href}')
    counts['public_html_files'] = len(public)
    return dict(counts)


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
    correction = json.loads((root / config['edition_correction_json']).read_text())
    require(str(config['site_version']) == str(correction['release']) and str(review['release']) == str(correction['intermediate_release']), 'Source review and edition correction have explicit release lineage')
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
    require('PUB:V11:V05' not in by, 'Superseded loop edition is absent from the current graph')
    if baseline:
        baseline_config = json.loads((baseline / 'source/site_config.json').read_text())
        previous = json.loads((baseline / baseline_config['payload_json']).read_text())
        for filename in ('source/ndse2_book.json', 'UPDATE_v13_6_20261123.html', 'verification/book_release.json'):
            require((root / filename).read_bytes() == (baseline / filename).read_bytes(),
                    'Historical book artifact unchanged: ' + filename)
    return {'passed_checks': len(checked), **counts}


def edition_audit(root, baseline, failures):
    config, december, payload = load_inputs(root)
    review = json.loads((root / config['edition_correction_json']).read_text())
    publications = json.loads((root / config['book_publications_json']).read_text())
    nodes = payload['nodes']
    by = {node['id']: node for node in nodes}
    retired = set(review['retired_node_ids'])
    aliases = review.get('node_aliases', {})
    checked = []

    def require(condition, name):
        (checked if condition else failures).append(name)

    require(config['site_version'] == review['release'] == '13.7.1', 'Current release is v13.7.1')
    require(review['base_release'] == '13.6' and review['intermediate_release'] == '13.7',
            'Cumulative release explicitly starts from v13.6 and includes v13.7')
    require(bool(retired) and not retired.intersection(by), 'Every reviewed retired node is absent from the current payload')
    require(all(old in retired and target in by for old, target in aliases.items()),
            'Every retired node alias resolves directly to a retained current node')
    require(review.get('volume_aliases') == {'V05-H': 'V05'}, 'Obsolete volume route resolves to the current Packt volume')
    require(not publications.get('archived_books'), 'Publication registry has no archived loop-book record')
    require(not any(node.get('kind') == 'archived_book_edition' for node in nodes),
            'Current graph has no archived book edition')
    require(all(volume['id'] != 'V05-H' for volume in payload['volumes']), 'Old volume is absent from graph groups and selectors')
    require(sum(node.get('collection') == 'B' for node in nodes) == 101, 'B contains 101 retained chapter and file records')
    require(sum(node.get('kind') == 'published_book' for node in nodes) == 7, 'Exactly seven current published books are represented')
    for book_id, volume, count, destination in [('PUB:PACKT', 'V05', 6, '9781808766404'),
                                               ('PUB:ESA', 'V07', 12, 'B0HSPH86CG')]:
        entries = [book for book in publications['books'] if book.get('node_id') == book_id]
        require(len(entries) == 1 and entries[0]['volume_id'] == volume, book_id + ' occurs once in the publication registry')
        require(destination in json.dumps(entries, ensure_ascii=False), book_id + ' has the verified edition destination')
        chapters = [node for node in nodes if node.get('collection') == 'R' and volume in node.get('volumes', [])]
        require(len(chapters) == count, book_id + ' has its complete chapter set')
        require({int(node['attributes']['chapter_number']) for node in chapters} == set(range(1, count + 1)),
                book_id + ' has a continuous, unique numbered table of contents')
    require(bool(review.get('esa_verification')), 'Current review includes explicit published-ESA verification')
    esa = by['PUB:ESA']['attributes']
    require(str(esa.get('edition_number')) == '1', 'ESA remains the first edition, independently of production revision')
    for field in ('publication_date', 'production_revision', 'production_revision_date', 'isbn_7x10'):
        require(esa.get(field) == review['esa_verification'].get(field), 'ESA publication metadata matches the final-source review: ' + field)
    require('5_6_2' in esa.get('metadata_source', ''), 'ESA metadata identifies the final production files')
    for kind, expected in [('book_mission', 8), ('book_appendix', 3)]:
        require(sum(node.get('kind') == kind and node.get('attributes', {}).get('volume_id') == 'V07' for node in nodes) == expected,
                'ESA retains its complete published ' + kind + ' set')
    raw = json.loads((root / config['graph_json']).read_text())
    require({node['id'] for node in raw['nodes']} == set(by), 'Raw JSON graph and normalized payload have identical current node IDs')
    tree = ET.parse(root / config['graph_graphml'])
    graphml_ids = {node.attrib['id'] for node in tree.findall('.//{http://graphml.graphdrawing.org/xmlns}node')}
    require(graphml_ids == set(by), 'GraphML contains exactly the current node IDs')
    for filename in ['source/' + config.get('atlas_source', 'atlas_current.html'), 'swe_knowledge_graph.html']:
        match = re.search(r'<script id="graph-data" type="application/json">(.*?)</script>',
                          (root / filename).read_text(), re.S)
        require(bool(match) and json.loads(match.group(1)) == payload, filename + ' embeds the canonical current payload')
    for catalogue in (root / 'data/catalogues').glob('*.json'):
        data = json.loads(catalogue.read_text())
        record_ids = {record['id'] for record in data.get('records', [])}
        require(not retired.intersection(record_ids), catalogue.name + ' contains no retired entity records')
        for field in ('reviewed_book_relationships', 'editorial_relationships', 'practice_relationships'):
            require(not any(edge.get('source') in retired or edge.get('target') in retired for edge in data.get(field, [])),
                    catalogue.name + ' has no retired endpoints in ' + field)
    practice = collections.defaultdict(list)
    for edge in payload['edges']:
        source = nodes[edge['source']]['id']
        target = nodes[edge['target']]['id']
        require(source not in retired and target not in retired, edge['id'] + ' has current endpoints')
        if edge.get('family') == 'practice':
            practice[source].append(edge)
    exclusions = {entry['source'] for entry in payload['meta']['practice_links'].get('exclusions', [])}
    for node in nodes:
        if node.get('collection') not in {'W', 'O', 'P', 'F', 'B', 'N', 'R'}:
            continue
        edges = practice[node['id']]
        require(bool(edges) != (node['id'] in exclusions), node['id'] + ' has exactly one practice-review disposition')
        if edges:
            require(sum(bool(edge.get('attributes', {}).get('primary')) for edge in edges) == 1,
                    node['id'] + ' has exactly one primary practice association')
        if node.get('collection') == 'R':
            require(bool(edges), node['id'] + ' has an explicit reviewed practice association')
    inventory = json.loads((root / 'source/page_inventory.json').read_text())
    historical_notes = {'UPDATE_v13_6_20261123.html', 'UPDATE_v13_7_20261201.html'}
    for filename in inventory:
        if filename in historical_notes:
            continue
        text = (root / filename).read_text()
        require('B0H9W2ST3F' not in text, filename + ' has no superseded loop-edition purchase link')
        require('Non-Deterministic Loop Engineering' not in text, filename + ' does not present the retired title as current')
    chapter_page = (root / 'catalogues/chapters/c13.html').read_text()
    require('This replacement is editorial, not a literal Packt citation.' in chapter_page,
            'NDSE2 chapter 13 distinguishes its original citation from editorial replacement reading')
    if baseline:
        prior_config = json.loads((baseline / 'source/site_config.json').read_text())
        previous = json.loads((baseline / prior_config['payload_json']).read_text())
        prior_ids = {node['id'] for node in previous['nodes']}
        require(prior_ids - set(by) == retired, 'Only the reviewed superseded-edition nodes disappear relative to v13.6')
        additions = {entry['id'] for entry in december['added']} | {entry['id'] for entry in december.get('topics_added', [])}
        require(set(by) - prior_ids == additions,
                'Exactly the reviewed thirty December sources and new topics are added relative to v13.6')
    return {'passed_checks': len(checked), 'retired_nodes': len(retired), 'node_aliases': len(aliases),
            'published_books': 7, 'reviewed_chapters': 18, 'retained_b_records': 101,
            'practice_reviewed_r_chapters': 18, 'current_public_html_checked': len(inventory)}



def current_book_browser_audit(root, executable, failures):
    from playwright.sync_api import sync_playwright

    counts = collections.Counter()
    checked = []

    def require(condition, name):
        if not condition:
            raise AssertionError(name)
        checked.append(name)

    def click(page, locator):
        target = locator.get_attribute('href')
        absolute = urljoin(page.url, target)
        require(absolute.startswith(origin + '/'), f'Click stays on local site: {target}')
        locator.click()
        page.wait_for_url(absolute)

    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(QuietHandler, directory=root))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    origin = f'http://127.0.0.1:{server.server_port}'
    launch_path = executable or shutil.which('chromium') or None
    books = {'v05': ('Loop Engineering for AI Agents', 6, '9781808766404'),
             'v07': ('Engineering Software with Agentic AI', 12, 'B0HSPH86CG')}
    graph = json.loads((root / 'data/graph/knowledge_graph_current.json').read_text())
    lookup = {n['id']: n for n in graph['nodes']}
    review = json.loads((root / 'source/book_chapter_review.json').read_text())
    contents = {b['volume'].lower(): b['chapters'] for b in review['books']}
    reviewed_ids = {n['id'] for n in graph['nodes'] if n.get('atlas_display', {}).get('collection') == 'R'}
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=launch_path, args=['--no-sandbox', '--disable-dev-shm-usage'])
            version = browser.version
            for scripts in (False, True):
                ctx = browser.new_context(java_script_enabled=scripts, viewport={'width': 1280, 'height': 960})
                page = ctx.new_page()
                page.set_default_timeout(10000)
                page.on('pageerror', lambda e: failures.append('JavaScript: ' + str(e)))
                page.on('response', lambda r: failures.append(f'HTTP {r.status}: {r.url}') if
                        r.url.startswith(origin + '/') and r.status >= 400 else None)
                for slug, (title, chapter_count, identifier) in books.items():
                    page.goto(origin + '/catalogues/volumes.html')
                    book_link = page.locator(f'main a[href="volumes/{slug}.html"]').filter(has_text=title)
                    click(page, book_link.first)
                    require(title.lower() in page.locator('main h1').inner_text().lower(), title + ' volume heading')
                    require(page.locator(f'main a[href*="{identifier}"]').count() > 0, title + ' edition destination')
                    require(not page.locator('a[href*="B0H9W2ST3F"]').count(), title + ' has current storefront')
                    toc = page.locator('main section').filter(has=page.get_by_role('heading', name='Contents', exact=True))
                    chapters = toc.locator('ol > li > a')
                    require(chapters.count() == chapter_count, title + ' complete numbered contents')
                    volume_url = page.url
                    if scripts:
                        page.set_viewport_size({'width': 390, 'height': 844})
                        require(page.evaluate('document.documentElement.scrollWidth <= innerWidth + 2'),
                                title + ' fits a mobile viewport')
                        cover = page.locator('main .book-cover img').first
                        require(cover.evaluate('el => el.complete && el.naturalWidth > 0 && '
                                               'el.getBoundingClientRect().width > 0 && !!el.alt.trim()'),
                                title + ' cover loads with alternative text')
                        counts['mobile_volume_pages'] += 1
                        page.set_viewport_size({'width': 1280, 'height': 960})
                    chapter_links = []
                    for index in range(chapter_count):
                        item = chapters.nth(index)
                        href = urljoin(volume_url, item.get_attribute('href'))
                        rid = unquote(urlsplit(href).fragment)
                        node = lookup[rid]
                        expected = contents[slug][index]
                        require(rid == expected['id'] and node['label'] == expected['title'],
                                title + ' chapter ' + str(index + 1) + ' agrees with the reviewed contents')
                        require(rid in reviewed_ids and node['volume_id'].lower() == slug
                                and int(node['chapter_number']) == index + 1 and item.inner_text().strip() == node['label'],
                                title + ' chapter ' + str(index + 1) + ' matches its ordered source record')
                        chapter_links.append((rid, href))
                    # Every chapter has a permanent anchor, reciprocal parent and topic routes.
                    click(page, chapters.first)
                    if scripts:
                        selector = page.locator('select[name="group"]')
                        selector.select_option(slug.upper())
                        require(page.locator('[data-record]:visible').count() == chapter_count,
                                title + ' catalogue filters to the correct book')
                        selector.select_option('')
                        require(page.locator('[data-record]:visible').count() == len(reviewed_ids),
                                title + ' clearing the catalogue filter restores every chapter')
                    for rid, href in chapter_links:
                        article = page.locator(f'[data-record][id="{rid}"]')
                        require(article.count() == 1, rid + ' exists once')
                        parent = article.locator('.chapter-volume a')
                        require(urljoin(href, parent.get_attribute('href')) == volume_url, rid + ' chapter to parent')
                        topics = article.locator('.chapter-connections a[href*="topics/"]')
                        require(topics.count() > 0, rid + ' chapter to topic')
                        counts['chapter_checks'] += 1
                    rid, href = chapter_links[0]
                    article = page.locator(f'[data-record][id="{rid}"]')
                    topic = article.locator('.chapter-connections a[href*="topics/"]').first
                    click(page, topic)
                    topic_url = page.url
                    reciprocal = page.locator('.chapter-connections a').filter(has_text=lookup[rid]['label'])
                    require(reciprocal.count() > 0 and urljoin(topic_url, reciprocal.first.get_attribute('href')) == href,
                            rid + ' topic to same chapter')
                    # Open an external-corpus record through this topic when present.
                    ext_record = page.locator('main a[href*="polimi.html#"], main a[href*="osmani.html#"], '
                                              'main a[href*="pragmatic-engineer.html#"], main a[href*="fowler.html#"]')
                    if ext_record.count():
                        click(page, ext_record.first)
                        record_id = unquote(urlsplit(page.url).fragment)
                        require(page.locator(f'[data-record][id="{record_id}"]').count() == 1, rid + ' topic to corpus record')
                        counts['topic_to_corpus_record_routes'] += 1
                        record = page.locator(f'[data-record][id="{record_id}"]')
                        topic_path = urlsplit(topic_url).path.split('/')[-1]
                        backlink = record.locator(f'a[href$="topics/{topic_path}"]').first
                        require(backlink.count() == 1, record_id + ' links back to the same topic')
                        if not backlink.is_visible():
                            container = backlink.locator('xpath=ancestor::details[1]')
                            container.locator('summary').first.click()
                        click(page, backlink)
                    click(page, page.locator('.chapter-connections a').filter(has_text=lookup[rid]['label']).first)
                    if scripts:
                        graph_link = article.locator('.record-links a[href*="swe_knowledge_graph.html"]').first
                        click(page, graph_link)
                        page.wait_for_function('id => window.atlasDiagnostics?.().selected === id', arg=rid)
                        diagnostics = page.evaluate('atlasDiagnostics()')
                        require(diagnostics['sourceCounts'].get('R') == len(reviewed_ids)
                                and diagnostics['visibleSources'] == len(reviewed_ids), 'R graph filter isolates reviewed chapters')
                        back = page.locator('#inspectorBody a').filter(has_text='static catalogue')
                        if not back.count():
                            back = page.locator('#inspectorBody a[href*="catalogues/"]').filter(has_text='chapter')
                        require(back.count() > 0 and urljoin(page.url, back.first.get_attribute('href')) == href,
                                rid + ' graph inspector returns to same static record')
                        click(page, back.first)
                        counts['graph_round_trips'] += 1
                    click(page, article.locator('.chapter-volume a'))
                    require(page.url == volume_url, rid + ' book–chapter–topic round trip')
                    counts['book_routes'] += 1
                if scripts:
                    page.goto(origin + '/swe_knowledge_graph.html')
                    page.locator('#reviewedBooks').click()
                    page.wait_for_function("window.atlasDiagnostics?.().sourceCounts.R === 18")
                    diag = page.evaluate('atlasDiagnostics()')
                    visible = set(diag['visibleNodeIDs'])
                    edges = set(diag['visibleEdgeIDs'])
                    wanted_topics = {t['id'] for t in review['new_topics']}
                    require(diag['visibleSources'] == 18 and diag['grouping'] == 'volume',
                            'Book preset isolates both books’ chapters and groups by volume')
                    require(reviewed_ids | wanted_topics | {'PUB:PACKT', 'PUB:ESA'} <= visible,
                            'Book preset shows every chapter, both editions and all new topics')
                    for relation in ('BOOK_CHAPTER_OF', 'BOOK_CHAPTER_TOPIC'):
                        expected = {e['id'] for e in graph['edges'] if e['relation'] == relation}
                        require(expected and expected <= edges, 'Book preset displays all ' + relation + ' edges')
                        counts[relation.lower() + '_visible_edges'] = len(expected)
                    page.locator('[data-tab="sources"]').click()
                    for node_id in ('PACKT:C01', 'PUB:PACKT'):
                        page.locator('[data-result-node]').get_by_text(node_id, exact=True).click()
                        page.wait_for_function('id => atlasDiagnostics().selected === id', arg=node_id)
                        inspector = page.locator('#inspectorBody')
                        parent = inspector.locator('a[href="catalogues/volumes/v05.html"]')
                        require(parent.count() == 1 and parent.is_visible(), node_id + ' inspector offers parent volume')
                        if node_id == 'PACKT:C01':
                            entry = inspector.locator('a[href="catalogues/reviewed-chapters.html#PACKT%3AC01"]')
                            require(entry.count() == 1 and entry.is_visible(),
                                    'Chapter selected in graph offers its static chapter entry')
                        else:
                            click(page, parent)
                            require('Loop Engineering for AI Agents' in page.locator('main h1').inner_text(),
                                    'Selected Packt graph publication opens its catalogue volume')
                    counts['preset_new_topics'] = len(wanted_topics)
                ctx.close()
            browser.close()
        require(counts['topic_to_corpus_record_routes'] >= 2, 'At least one tested topic opens external-corpus records in both modes')
    finally:
        server.shutdown()
        server.server_close()
    return {'browser': version, 'passed_checks': len(checked), **counts}


def replacement_browser_audit(root, executable, failures):
    from playwright.sync_api import sync_playwright

    config, _, payload = load_inputs(root)
    review = json.loads((root / config['edition_correction_json']).read_text())
    by = {node['id']: node for node in payload['nodes']}
    aliases = review['node_aliases']
    checked = []

    def require(condition, name):
        if not condition:
            raise AssertionError(name)
        checked.append(name)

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
                page.on('pageerror', lambda error: failures.append('JavaScript: ' + str(error)))
                page.on('response', lambda response: failures.append(f'HTTP {response.status}: {response.url}') if
                        response.url.startswith(origin + '/') and response.status >= 400 else None)
                page.goto(origin + '/catalogues/volumes/v05-h.html')
                require('This book record has moved' in page.locator('main h1').inner_text(),
                        'Old volume route is an explicit replacement notice with JavaScript ' + str(scripts))
                require(page.locator('main [data-record]').count() == 0, 'Replacement notice creates no duplicate edition card')
                page.locator('main a[href="v05.html"]').click()
                page.wait_for_url(origin + '/catalogues/volumes/v05.html')
                require('Loop Engineering for AI Agents' in page.locator('main h1').inner_text(),
                        'Old volume route reaches the Packt edition with JavaScript ' + str(scripts))
                for old_id in [old for old in aliases if old.startswith('B')]:
                    page.goto(origin + '/catalogues/books.html#' + quote(old_id, safe=''))
                    anchor = page.locator('[id="' + old_id + '"]')
                    require(anchor.count() == 1 and anchor.get_attribute('data-record') is None,
                            old_id + ' is a replacement anchor, not a current record')
                    destination = anchor.locator('a').get_attribute('href')
                    fragment = unquote(urlsplit(destination).fragment)
                    expected = aliases[old_id]
                    require((fragment == expected) if by[expected].get('collection') else 'v05.html' in destination,
                            old_id + ' static bookmark identifies its reviewed replacement')
                page.goto(origin + '/catalogues/reviewed-chapters.html')
                require(page.locator('select[name="group"] option[value="V05-H"]').count() == 0,
                        'Reviewed-book selector has no obsolete edition')
                if scripts:
                    examples = []
                    for prefix in ('PUB:', 'B10', 'OCC:LOOP:R', 'OCC:LOOP:T'):
                        example = next((old for old in aliases if old.startswith(prefix)), None)
                        if example:
                            examples.append(example)
                    for old_id in examples:
                        target = aliases[old_id]
                        page.goto(origin + '/swe_knowledge_graph.html?node=' + quote(old_id, safe=''))
                        page.wait_for_function('id => window.atlasDiagnostics?.().selected === id', arg=target)
                        diagnostics = page.evaluate('atlasDiagnostics()')
                        require(old_id not in diagnostics['visibleNodeIDs'] and target in diagnostics['visibleNodeIDs'],
                                old_id + ' graph bookmark selects a current node without recreating the retired entity')
                        require(page.locator('[data-retired-route="' + old_id + '"]').count() == 1,
                                old_id + ' graph replacement explains its editorial status')
                    page.goto(origin + '/swe_knowledge_graph.html?collection=B,N,R&grouping=volume&group=V05-H')
                    page.wait_for_function('window.atlasDiagnostics?.().grouping === "volume"')
                    diagnostics = page.evaluate('atlasDiagnostics()')
                    require(all(group['id'] != 'V05-H' for group in diagnostics['groups']),
                            'Retired volume filter uses the current graph group')
                    require({node['id'] for node in payload['nodes'] if node.get('collection') == 'R'
                             and 'V05' in node.get('volumes', [])} <= set(diagnostics['visibleNodeIDs']),
                            'Retired volume filter exposes all six current Packt chapters')
                    page.goto(origin + '/catalogues/practice-map.html')
                    page.set_viewport_size({'width': 390, 'height': 844})
                    require(page.evaluate('document.documentElement.scrollWidth <= innerWidth + 2'),
                            'Expanded practice map fits a mobile viewport')
                context.close()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
    return {'browser': version, 'passed_checks': len(checked)}


def presentation_browser_audit(root, executable, failures):
    """Check the final ESA metadata and current audit links after presentation refinements."""
    from playwright.sync_api import sync_playwright

    config, _, payload = load_inputs(root)
    esa = next(node for node in payload['nodes'] if node['id'] == 'PUB:ESA')['attributes']
    checked = []

    def require(condition, name):
        if not condition:
            raise AssertionError(name)
        checked.append(name)

    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(QuietHandler, directory=root))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    origin = f'http://127.0.0.1:{server.server_port}'
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=executable or shutil.which('chromium') or None,
                                         args=['--no-sandbox', '--disable-dev-shm-usage'])
            version = browser.version
            page = browser.new_page(viewport={'width': 1280, 'height': 960})
            page.on('pageerror', lambda error: failures.append('JavaScript: ' + str(error)))
            page.goto(origin + '/catalogues/volumes/v07.html')
            metadata = page.locator('main dl.metadata').inner_text()
            for field in ('publication_date', 'production_revision', 'production_revision_date', 'isbn_7x10', 'metadata_source'):
                require(str(esa[field]) in metadata, 'ESA visibly displays the verified ' + field)
            require('First publication' in metadata and 'Production revision' in metadata,
                    'ESA distinguishes publication from production revision')
            page.set_viewport_size({'width': 390, 'height': 844})
            require(page.evaluate('document.documentElement.scrollWidth <= innerWidth + 2'), 'ESA metadata fits a mobile viewport')
            page.goto(origin + '/' + config['release_notes'])
            require('12 chapters, 8 missions and 3 appendices' in page.locator('main').inner_text(),
                    'Current release confirms the reviewed ESA structure')
            require(page.evaluate('document.documentElement.scrollWidth <= innerWidth + 2'), 'Final release notes fit a mobile viewport')
            page.goto(origin + '/verification/report.html')
            for filename in ('edition_1371_navigation.json', 'edition_1371_independent.json', 'edition_1371_packaging.json'):
                require(page.locator('main a[href="' + filename + '"]').count() == 1,
                        'Current verification page exposes ' + filename)
                require((root / 'verification' / filename).is_file(), 'Verification destination exists: ' + filename)
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
    return {'browser': version, 'passed_checks': len(checked)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--baseline', type=Path)
    parser.add_argument('--report', type=Path)
    parser.add_argument('--browser')
    parser.add_argument('--static-only', action='store_true')
    args = parser.parse_args()
    root = args.site.resolve()
    baseline = args.baseline.resolve() if args.baseline else None
    failures = []
    report = {'release': '13.7.1', 'delta_base': '13.6',
              'static': static_audit(root, failures),
              'source_revision': source_audit(root, baseline, failures),
              'edition_revision': edition_audit(root, baseline, failures)}
    if not args.static_only:
        for name, function in [('book_navigation', current_book_browser_audit),
                               ('source_navigation', source_browser_audit),
                               ('replacement_navigation', replacement_browser_audit),
                               ('presentation_navigation', presentation_browser_audit)]:
            try:
                report[name] = function(root, args.browser, failures)
            except Exception as error:
                failures.append(name + ': ' + str(error))
    report.update(passed=not failures, failures=failures)
    output = json.dumps(report, indent=2, ensure_ascii=False) + '\n'
    print(output)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(output, encoding='utf-8')
    return int(bool(failures))


if __name__ == '__main__':
    raise SystemExit(main())


