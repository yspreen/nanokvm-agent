.venv/bin/python bench/latency/check_pointer.py & g=$!
sleep .6
bash bench/latency/real_scroll.sh 850 428 208 224 |tee bench/results/real-down.json
kill $g
tail -5 bench/results/panel-real.log
