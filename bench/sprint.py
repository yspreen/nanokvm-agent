from postfix import *
import signal,threading

def stop():
    time.sleep(max(0,1797814945-time.time()))
    os.killpg(os.getpgrp(),signal.SIGTERM)

def sprint(idx,names):
    port=19930+idx
    url=f'http://127.0.0.1:{port}'
    sim=subprocess.Popen([sys.executable,'-m','kvm.sim','about:blank',str(port)])
    try:
        time.sleep(3)
        assert sim.poll() is None
        k=KVM(url)
        for i,t in enumerate(tasks):
            for name in names:
                path=dest/(name+'.jsonl')
                if path.exists() and len(path.read_text().splitlines())>i: continue
                if time.time()>1797814930: return
                row=run_task(k,url,get(name),t,'sonnet')
                if row.get('error'): raise RuntimeError(row['error'][:150])
                with path.open('a') as out: print(json.dumps(row),file=out)
    finally:
        sim.terminate()
        sim.wait()

assert os.getpid()==os.getpgrp()
threading.Thread(target=stop,daemon=True).start()
os.environ['KVM_VARIANT']='overlap=0,finish=point'
with ThreadPoolExecutor(2) as pool:
    a=pool.submit(sprint,0,['quadrant','vote','grid'])
    b=pool.submit(sprint,1,['tiles','zoomclick'])
    a.result()
    b.result()
