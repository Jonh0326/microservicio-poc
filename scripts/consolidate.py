"""POC evidence only: never represents authorization by ROP."""
import json, os, sys
from pathlib import Path
from collections import Counter

def load_report(folder, name):
    rc = int((folder / f'{name}.exit').read_text().strip())
    if rc not in (0, 1):
        raise ValueError(f'{name}: scan exit {rc}')
    data = json.loads((folder / f'{name}.json').read_text())
    projects = data if isinstance(data, list) else [data]
    if not projects:
        raise ValueError(f'{name}: no projects in response')
    findings = []
    for project in projects:
        if not isinstance(project, dict) or project.get('error') or not isinstance(project.get('vulnerabilities'), list):
            raise ValueError(f'{name}: unexpected report schema or scan error')
        for v in project['vulnerabilities']:
            if not isinstance(v, dict) or not isinstance(v.get('id'), str) or not v['id']:
                raise ValueError(f'{name}: finding without ID')
            findings.append(v)
    if rc == 1 and not findings:
        raise ValueError(f'{name}: exit 1 with no findings')
    return data, findings, rc

def main(src, dest):
    src, dest = Path(src), Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    errors, results, comparisons = [], {}, {}
    metadata = {}
    try:
        metadata = json.loads((src/'metadata.json').read_text())
        if not all(metadata.get(k) for k in ('GITHUB_SHA','POLICY_COMMIT','IMAGE_ID','CLI_VERSION')):
            raise ValueError('incomplete provenance')
    except (OSError, ValueError, TypeError, AttributeError) as e:
        errors.append(f'metadata: {e}')
    for prod in ('sca','container'):
        for mode in ('baseline','local','central'):
            name = f'{prod}-{mode}'
            try:
                raw, findings, rc = load_report(src, name)
                counts = Counter(v['id'] for v in findings)
                results[name] = dict(raw=raw, counts=counts, exit_code=rc, occurrences=len(findings))
            except (OSError, ValueError, TypeError) as e:
                errors.append(f'{name}: {e}')
        names = [f'{prod}-{mode}' for mode in ('baseline','local','central')]
        if all(name in results for name in names):
            baseline = results[names[0]]['counts']
            for mode, name in zip(('local','central'),names[1:]):
                compared = results[name]['counts']
                comparisons[f'{prod}-{mode}'] = {
                    'baseline_occurrences': sum(baseline.values()), 'compared_occurrences': sum(compared.values()),
                    'missing_ids': sorted(baseline.keys()-compared.keys()),
                    'reduced_occurrences_by_id': dict(baseline-compared),
                    'added_occurrences_by_id': dict(compared-baseline)}
    if os.environ.get('SCAN_JOB_RESULT','success') != 'success':
        errors.append('Scan job not successful')
    def save(name, obj):
        (dest/name).write_text(json.dumps(obj,indent=2,ensure_ascii=False)+'\n')
    save('comparison.json', {'metadata':metadata,'comparisons':comparisons,'errors':errors})
    payload={'schema':'poc-not-rop-contract-v1','authorization':'NOT_EVALUATED','status':'INCOMPLETE' if errors else 'EVIDENCE_READY_FOR_REVIEW',
        'metadata':metadata,'errors':errors,'coverage':{'sca':'ignore-policy','container':'explicit empty policy; unfiltered coverage NOT certified','sast':'not included'},
        'reports':{name: results[name]['raw'] for name in ('sca-baseline','container-baseline') if name in results}}
    save('rop-payload-poc.json',payload)
    summary=['## Snyk policy comparison (POC only)','', '| Scan | Baseline occurrences | Compared occurrences | IDs absent |','|---|---:|---:|---:|']
    for k,v in comparisons.items():
        summary.append(f"| {k} | {v['baseline_occurrences']} | {v['compared_occurrences']} | {len(v['missing_ids'])} |")
    summary += ['', 'No ROP authorization: payload is a candidate, not a release decision.', 'Container baseline is not certified unfiltered.']
    if errors: summary += ['', 'Incomplete evidence; no authorization possible. See comparison.json.']
    report='\n'.join(summary)+'\n'; (dest/'summary.md').write_text(report)
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as f: f.write(report)
    print(report)
    return bool(errors)
if __name__=='__main__':
    sys.exit(main(*sys.argv[1:]))
