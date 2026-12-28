.venv/bin/python bench/latency/document_panel.py >bench/results/panel-real.log 2>&1 & p=$!
echo $p >bench/results/panel-real.pid
.venv/bin/python bench/latency/check_pointer.py & g=$!
wait $p
kill $g
