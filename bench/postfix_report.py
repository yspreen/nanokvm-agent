"""Refresh the post-fix summary from checkpointed trials."""
import json, statistics, time
from postfix import dest, strategies, tasks

def score(rows):
    return f"{sum(r['ok'] for r in rows)}/{len(rows)}" if rows else '—'

def refresh():
    lines = ['# Post-fix synthetic NanoKVM benchmark', '', time.strftime('Updated %Y-%m-%d %H:%M:%S %Z'), '',
             'Sonnet via Claude CLI, except local ocr_text. Each task starts at the initial viewport. Scroll-flagged targets are scored separately. No automatic scrolling in the click test. Latency covers localization, excluding initial screenshot and final click. Concurrent workers share machine resources. Partial rows cover different prefixes and should not be ranked.', '',
             'OCR pick includes icons. Grid, tiles and quadrant use point finishing, with zero overlap for tiles and quadrant. Provider errors are retried and excluded.', '',
             '| Strategy | Completed | Hits | Unflagged | Scroll flagged | Median seconds | Calls |',
             '|---|---:|---:|---:|---:|---:|---:|']
    total = 0
    for name in strategies:
        path = dest/(name+'.jsonl')
        data = path.read_bytes() if path.exists() else b''
        rows = [json.loads(line) for line in data.split(b'\n')[:-1]]
        total += len(rows)
        if rows:
            lines.append(f"| {name} | {len(rows)} | {score(rows)} | {score([r for r in rows if not r.get('scroll')])} | {score([r for r in rows if r.get('scroll')])} | {statistics.median(r['secs'] for r in rows):.2f} | {sum(r['calls'] for r in rows)} |")
    lines.insert(2,f'{total} of {len(tasks)*len(strategies)} trials recorded.\n')
    (dest/'summary.md').write_text('\n'.join(lines)+'\n')
    return total == len(tasks)*len(strategies)

if __name__=='__main__':
    import sys
    while not refresh() and '--watch' in sys.argv:
        time.sleep(30)
