from reliability import *
refresh()
methods={'guarded-sonnet':'Guarded Sonnet','guarded-terra':'Guarded Terra','direct':'Direct Sonnet'}
data={k:load(k) for k in methods}
n=min(map(len,data.values()))
same={k:v[:n] for k,v in data.items()}
print('\n'.join(table(same)))
for k,rs in same.items():
    print(k,[(r['target'],r['hit']) for r in rs if r['x'] is not None and not r['ok']][:8])
body=''
for k,rs in same.items():
    hits=sum(r['ok'] for r in rs)
    skips=sum(r['x'] is None for r in rs)
    errors=n-hits-skips
    duration=statistics.median(r['secs'] for r in rs)
    bars=''.join(f'<span style="width:{100*v/n}%;background:{color}"></span>' for v,color in zip([hits,errors,skips],['#159b80','#e65c47','#94a3b866']))
    body+=f'<div class="row"><b>{methods[k]}</b><div class="bar">{bars}</div><div>{hits} / {errors} / {skips}</div><strong>{duration:.1f}s</strong></div>'
html=f"""<!doctype html><html><head><meta charset="utf-8"><style>
body{{margin:14px;font:14px system-ui;color:var(--foreground)}}h3{{margin:0 0 8px}}p{{font-size:12px;opacity:.8}}.row{{display:grid;grid-template-columns:130px 1fr 92px 48px;align-items:center;gap:10px;padding:9px 0;font-variant-numeric:tabular-nums}}.bar{{display:flex;height:17px;border-radius:4px;overflow:hidden}}strong{{text-align:right}}@media(max-width:540px){{.row{{grid-template-columns:1fr 100px 48px}}.bar{{grid-row:2;grid-column:1/-1}}}}
</style></head><body><h3>Same {n} synthetic tasks</h3><p><b style="color:#159b80">Correct</b> / <b style="color:#e65c47">Missed</b> / Refused &nbsp; · &nbsp; Median decision time at right</p>{body}</body></html>"""
(dest/'comparison.html').write_text(html)
