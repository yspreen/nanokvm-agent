"""Resume the post-fix synthetic matrix. One private simulator per worker."""
import json, os, subprocess, sys, time, socket, statistics
from concurrent.futures import ThreadPoolExecutor
from run import ROOT, KVM, get, run_task
from kvm import llm

dest = ROOT/'results'/'postfix'
dest.mkdir(exist_ok=True, parents=True)
tasks = json.loads((ROOT/'tasks_hard.json').read_text())
strategies = 'direct ocr_text ocr_pick som cursor refine zoomclick vote grid quadrant tiles'.split()
original = llm.ask
def checked(*args, **kwargs):
    try:
        return original(*args, **kwargs)
    except Exception as exc:
        (dest/'provider-errors.log').open('a').write(f'{time.ctime()} {str(exc)[:180]}\n')
        raise
llm.ask = checked

def worker(idx):
    port = 19881+idx
    url = f'http://127.0.0.1:{port}'
    with socket.socket() as s:
        s.bind(('127.0.0.1',port))
    sim = subprocess.Popen([sys.executable,'-m','kvm.sim','about:blank',str(port)])
    try:
        time.sleep(3)
        assert sim.poll() is None
        k = KVM(url)
        for name in strategies[idx::4]:
            path = dest/(name+'.jsonl')
            rows = [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []
            for i,task in enumerate(tasks):
                if i<len(rows):
                    assert all(rows[i][key]==value for key,value in task.items())
                    continue
                for delay in [0,10,60,300,900,1800,3600,3600]:
                    time.sleep(delay)
                    row = run_task(k,url,get(name),task,'sonnet')
                    if not row.get('error'):
                        break
                    print(name,i,row['error'][:120],flush=True)
                else:
                    raise RuntimeError(f'{name} blocked on task {i}')
                with path.open('a') as out:
                    print(json.dumps(row),file=out)
                rows.append(row)
            print(name,len(rows),sum(r['ok'] for r in rows),statistics.median(r['secs'] for r in rows),flush=True)
    finally:
        sim.terminate()
        sim.wait()
if __name__=='__main__':
    os.environ['OCRPICK_ICONS']='1'
    os.environ['KVM_VARIANT']='overlap=0,finish=point'
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(worker,range(4)))
