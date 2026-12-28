"""Live strict hit testing, including wrong clicks outside instrumented controls."""
import json, statistics, time, sys
from postfix import dest, strategies, tasks

names = ['guarded-sonnet','guarded-terra',*strategies]

def load(name):
    p=dest/(name+'.jsonl')
    rows=[json.loads(s) for s in p.read_bytes().split(b'\n')[:-1]] if p.exists() else []
    for row, task in zip(rows,tasks):
        assert all(row[k]==v for k,v in task.items()) and not row.get('error')
    return rows

def table(data):
    lines=['| Method | Trials | Hits | Wrong control | Other miss | Refused | Hit / attempt | Wrong / click | Median s |',
           '|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    for name,rows in data.items():
        n=len(rows)
        if not n:
            lines.append(f'| {name} | 0 | — | — | — | — | — | — | — |')
            continue
        h=sum(r['ok'] for r in rows)
        a=sum(r['x'] is None for r in rows)
        w=sum(not r['ok'] and r['hit'] is not None for r in rows)
        bad=f'{(n-a-h)/(n-a):.1%}' if n>a else '—'
        lines.append(f"| {name} | {n} | {h} | {w} | {n-a-h-w} | {a} | {h/n:.1%} | {bad} | {statistics.median(r['secs'] for r in rows):.2f} |")
    return lines

def refresh():
    data={n:load(n) for n in names}
    shared=min(len(r) for r in data.values() if r)
    total=sum(map(len,data.values()))
    lines=['# Synthetic click reliability','',time.strftime('%Y-%m-%d %H:%M:%S %Z'),f'{total} of {len(data)*len(tasks)} trials','',
           '## Same tasks for every started method','',*table({n:r[:shared] for n,r in data.items()}),'',
           '## All completed trials (unequal samples)','',*table(data),'',
           'Wrong / click includes any dispatched miss. Hit / attempt includes refusals in the denominator. Times include localization and guarded recapture, excluding initial capture and dispatch. All model methods use Sonnet except guarded-terra. OCR text uses no model. Tasks start at the initial viewport, including 43 scroll tasks. No provider errors counted as clicks.',
           '', 'Recommendation: use guarded mode for reversible actions only. Require independent confirmation for consequential actions. Even 0 wrong in 284 dispatched clicks gives a one-sided 95% binomial upper bound of about 1.05% under independent representative sampling. These fixtures do not establish that assumption.']
    tmp=dest/'reliability.tmp'
    tmp.write_text('\n'.join(lines)+'\n')
    tmp.replace(dest/'reliability.md')
    return all(len(r)==len(tasks) for r in data.values())

if __name__=='__main__':
    while not refresh() and '--watch' in sys.argv:
        time.sleep(30)
