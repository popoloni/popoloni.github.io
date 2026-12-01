#!/usr/bin/env python3
"""Verify the cumulative v13.6 to v13.7.1 rebuild and package the publication files."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from atlas_graph import extract_payload, payload_sha256
from atlas_validate import validate_exports


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory(root):
    result = {}
    for path in sorted(root.rglob('*')):
        relative = path.relative_to(root)
        if '.git' in relative.parts or '__pycache__' in relative.parts or path.suffix == '.pyc' or not path.is_file():
            continue
        if path.is_symlink():
            raise ValueError('Package contains a symlink: ' + str(relative))
        result[relative.as_posix()] = digest(path)
    return result


def run(command, cwd):
    result = subprocess.run(command, cwd=cwd, check=True, text=True, capture_output=True)
    return result.stdout.strip()


def verify_exports(site):
    C = load(site / 'source/site_config.json')
    D = load(site / C['payload_json'])
    raw = load(site / C['graph_json'])
    checks = []

    def check(name, passed, details=None):
        checks.append({'name': name, 'passed': bool(passed), 'details': details})
        if not passed:
            raise ValueError(name + ': ' + str(details))

    validate_exports(site, C, D, raw, check)
    check('Current graph template contains the canonical payload',
          extract_payload((site / 'source/atlas_current.html').read_text()) == D)
    check('Published graph page contains the canonical payload',
          extract_payload((site / 'swe_knowledge_graph.html').read_text()) == D)
    for col in C['collections']:
        expected = [n for n in D['nodes'] if n['collection'] == col['code']]
        catalogue = load(site / ('data/catalogues/' + col['slug'] + '.json'))
        check(col['code'] + ' JSON catalogue has every current record',
              {n['id'] for n in catalogue['records']} == {n['id'] for n in expected})
        with (site / ('data/catalogues/' + col['slug'] + '.csv')).open(newline='', encoding='utf-8-sig') as file:
            rows = list(csv.DictReader(file))
        check(col['code'] + ' CSV catalogue has every current record',
              {n['id'] for n in rows} == {n['id'] for n in expected})
        if col['code'] in ('W', 'P'):
            lookup = {n['id']: n for n in catalogue['records']}
            check(col['code'] + ' current source annotations agree with the JSON export',
                  all(all(lookup[n['id']][field] == n[field] for field in ('label', 'summary', 'limitation', 'url', 'authors')) for n in expected))
    return checks


def verify_rebuild(baseline, site):
    inputs = ['source/automation/update_december.py', 'source/build_site.py',
              'source/automation/build_site.py', 'source/practice_links_ui.py',
              'source/automation/practice_links_ui.py', 'source/december_review.json',
              'source/automation/update_edition_1371.py', 'source/edition_correction_review.json',
              'source/atlas_navigation_patch.js', 'source/build_ndse2_pages.py',
              'source/automation/build_ndse2_pages.py']
    with tempfile.TemporaryDirectory(prefix='atlas-1371-rebuild-') as name:
        replay = Path(name)
        for path in inventory(baseline):
            target = replay / path
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(baseline / path, target)
        for path in inputs:
            target = replay / path
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(site / path, target)
        run([sys.executable, '-B', 'source/automation/update_december.py', '--baseline', str(baseline), '--destination', '.'], replay)
        run([sys.executable, '-B', 'source/automation/update_edition_1371.py', '--destination', '.'], replay)
        run([sys.executable, '-B', 'source/build_site.py'], replay)
        paths = set(load(site / 'source/page_inventory.json'))
        paths.update(['README.md', 'DEPLOYMENT.md', 'ATTRIBUTION.md', 'assets/books.css',
            'source/site_config.json', 'source/atlas_current.html', 'source/build_summary.json',
            'source/page_inventory.json', 'data/graph/atlas_payload_current.json',
            'data/graph/knowledge_graph_current.json', 'data/graph/knowledge_graph_current.graphml',
            'data/practice_links.json', 'data/practice_coverage.json', 'data/catalogue-data.zip',
            'source/book_publications.json', 'source/book_chapter_review.json',
            'data/updates/edition_retirement_v13_7_1.json', 'verification/edition_1371_release.json'])
        paths.update(p.relative_to(site).as_posix() for p in (site / 'data/catalogues').glob('*') if p.is_file())
        mismatches = [p for p in sorted(paths) if not (replay / p).is_file() or digest(replay / p) != digest(site / p)]
        if mismatches:
            raise ValueError('Clean rebuild differs: ' + ', '.join(mismatches))
        return {'passed': True, 'compared_generated_files': len(paths),
                'method': 'Clean v13.6 files plus only the reviewed input and changed generator scripts; no current graph or generated page copied into the replay.',
                'overlay_inputs': inputs, 'output_sha256': {p: digest(site / p) for p in sorted(paths)}}


def write_zip(path, site, names):
    with zipfile.ZipFile(path, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name in sorted(names):
            info = zipfile.ZipInfo(name, date_time=(2026, 12, 1, 0, 0, 0))
            info.external_attr = 0o644 << 16
            archive.writestr(info, (site / name).read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', required=True, type=Path)
    parser.add_argument('--site', required=True, type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--verify-only', action='store_true')
    args = parser.parse_args()
    baseline, site = args.baseline.resolve(), args.site.resolve()
    exports = verify_exports(site)
    rebuild = verify_rebuild(baseline, site)
    verification = {'release': '13.7.1', 'reviewed_on': '2026-12-01', 'exports': exports, 'clean_rebuild': rebuild}
    if args.verify_only:
        save(site / 'verification/edition_1371_reproducibility.json', verification)
        print(json.dumps({'export_checks': len(exports), 'clean_rebuild_files': rebuild['compared_generated_files'], 'passed': True}))
        return
    if not args.output:
        raise ValueError('--output is required for packaging')
    nav = load(site / 'verification/edition_1371_navigation.json')
    if not nav.get('passed') or not nav.get('book_navigation') or not nav.get('source_navigation') or not nav.get('replacement_navigation'):
        raise ValueError('Successful current browser and navigation checks are required before packaging')
    independent = load(site / 'verification/edition_1371_independent.json')
    if independent.get('passed') is not True:
        raise ValueError('The independent edition audit must pass before packaging')
    for key, path in [('current_payload_file_sha256', 'data/graph/atlas_payload_current.json'),
                      ('migration_source_sha256', 'source/automation/update_edition_1371.py'),
                      ('review_file_sha256', 'source/edition_correction_review.json'),
                      ('ledger_file_sha256', 'data/updates/edition_retirement_v13_7_1.json')]:
        if independent['inputs'][key] != digest(site / path):
            raise ValueError('Independent audit no longer matches ' + path)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    # First create the deterministic report/manifest paths. Counts and names are
    # fixed before hashes; the manifest does not attempt to hash itself.
    report_path = site / 'verification/edition_1371_packaging.json'
    manifest_path = site / 'DELTA_MANIFEST_v13_7_1.json'
    save(report_path, verification)
    save(manifest_path, {})
    (site / 'SHA256SUMS.txt').touch()
    original, current = inventory(baseline), inventory(site)
    removed = sorted(set(original) - set(current))
    if removed:
        raise ValueError('A copy-only delta cannot delete baseline files: ' + str(removed))
    changed = sorted(name for name, sha in current.items() if original.get(name) != sha)
    # These three paths are refreshed below, so include them in the delta even
    # if their temporary bytes coincidentally match a prior package.
    changed = sorted(set(changed) | {'SHA256SUMS.txt', 'DELTA_MANIFEST_v13_7_1.json', 'verification/edition_1371_packaging.json'})
    verification['zip_reconstruction'] = {
        'passed': True, 'method': 'Extract actual full ZIP; extract baseline files and overlay actual delta ZIP; compare complete file sets and SHA-256 for every file.',
        'baseline_commit': '02ec3faa823ddc4091ac50384a6f1984c938c8b2',
        'baseline_files': len(original), 'full_files': len(current), 'delta_files': len(changed),
        'added_files': len(set(current) - set(original)), 'removed_files': [],
        'full_checksum_manifest': 'SHA256SUMS.txt'}
    verification['browser_verification'] = {'path': 'verification/edition_1371_navigation.json', 'sha256': digest(site / 'verification/edition_1371_navigation.json'), 'passed': True}
    verification['independent_verification'] = {'path': 'verification/edition_1371_independent.json', 'sha256': digest(site / 'verification/edition_1371_independent.json'), 'passed': True}
    verification['passed'] = True
    save(report_path, verification)
    manifest = {'release': '13.7.1', 'date': '2026-12-01', 'baseline_release': '13.6',
        'baseline_commit': '02ec3faa823ddc4091ac50384a6f1984c938c8b2',
        'baseline_payload_sha256': load(site / 'source/december_review.json')['baseline']['payload_sha256'],
        'instructions': 'Copy the included files into the v13.6 root, preserving paths. No deletions. Current hashes are in SHA256SUMS.txt.',
        'full_file_count': len(current), 'delta_file_count': len(changed),
        'added_paths': sorted(set(current) - set(original)),
        'replaced_paths': sorted(name for name in changed if name in original),
        'removed_paths': [], 'baseline_files_sha256': original}
    save(manifest_path, manifest)
    current = inventory(site)
    (site / 'SHA256SUMS.txt').write_text(''.join(f'{sha}  {name}\n' for name, sha in sorted(current.items()) if name != 'SHA256SUMS.txt'), encoding='utf-8')
    current = inventory(site)
    actual_changed = sorted(name for name, sha in current.items() if original.get(name) != sha)
    if actual_changed != changed:
        raise ValueError('Delta membership changed during manifest finalization')
    complete = output / 'Knowledge_Atlas_v13_7_1_Complete.zip'
    delta = output / 'Knowledge_Atlas_v13_7_1_Delta_from_v13_6.zip'
    write_zip(complete, site, current)
    write_zip(delta, site, changed)
    with tempfile.TemporaryDirectory(prefix='atlas-1371-zip-proof-') as name:
        check_root = Path(name)
        unpacked, overlaid = check_root / 'full', check_root / 'baseline-plus-delta'
        with zipfile.ZipFile(complete) as z:
            if z.testzip() is not None:
                raise ValueError('Corrupt complete archive')
            z.extractall(unpacked)
        for path in original:
            target = overlaid / path
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(baseline / path, target)
        with zipfile.ZipFile(delta) as z:
            if z.testzip() is not None:
                raise ValueError('Corrupt delta archive')
            z.extractall(overlaid)
        if inventory(unpacked) != current or inventory(overlaid) != current:
            raise ValueError('Actual ZIP extraction proof failed')
        for line in (unpacked / 'SHA256SUMS.txt').read_text().splitlines():
            expected, path = line.split('  ', 1)
            if digest(unpacked / path) != expected:
                raise ValueError('Extracted-file checksum differs: ' + path)
    shutil.copyfile(site / 'AGGIORNARE_v13_7_1.md', output / 'AGGIORNARE_v13_7_1.md')
    shutil.copyfile(report_path, output / 'Verifica_pacchetti_v13_7_1.json')
    receipts = {'release': '13.7.1', 'baseline_commit': manifest['baseline_commit'], 'full_files': len(current),
        'delta_files': len(changed), 'added_files': len(manifest['added_paths']),
        'complete': {'file': complete.name, 'bytes': complete.stat().st_size, 'sha256': digest(complete)},
        'delta': {'file': delta.name, 'bytes': delta.stat().st_size, 'sha256': digest(delta)},
        'baseline_plus_delta_equals_complete': True, 'all_extracted_checksums_pass': True}
    save(output / 'Manifest_consegna_v13_7_1.json', receipts)
    (output / 'SHA256_ARCHIVI_v13_7_1.txt').write_text(f"{receipts['complete']['sha256']}  {complete.name}\n{receipts['delta']['sha256']}  {delta.name}\n", encoding='utf-8')
    print(json.dumps(receipts, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
