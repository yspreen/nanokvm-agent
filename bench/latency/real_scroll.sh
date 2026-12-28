# KVM_SSH=user@server, KVM_REMOTE_DIR=checkout on that server, with its own .env
ssh -o ExitOnForwardFailure=yes -R 32597:127.0.0.1:32597 "$KVM_SSH" "cd $KVM_REMOTE_DIR && uv run --env-file .env --extra live python - $*" <bench/latency/real_scroll.py
