import sys, subprocess, time, json, socket
from postfix import dest, tasks, get, run_task, KVM

model = sys.argv[1]
assert model in ('sonnet','terra')
port = 19910 + int(model=='terra')
with socket.socket() as sock:
    sock.bind(('127.0.0.1',port))
sim = subprocess.Popen([sys.executable,'-m','kvm.sim','about:blank',str(port)])
try:
    time.sleep(3)
    assert sim.poll() is None
    url = f'http://127.0.0.1:{port}'
    k = KVM(url)
    path = dest/f'guarded-{model}.jsonl'
    rows = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
    for i,t in enumerate(tasks):
        if i<len(rows):
            assert all(rows[i][key]==value for key,value in t.items())
            continue
        for delay in (0,30,120,600,1800,3600,3600):
            time.sleep(delay)
            row=run_task(k,url,get('guarded'),t,model)
            if not row.get('error'):
                break
        else:
            raise RuntimeError(f'blocked at {i}')
        with path.open('a') as output:
            print(json.dumps(row),file=output)
finally:
    sim.terminate()
    sim.wait()
