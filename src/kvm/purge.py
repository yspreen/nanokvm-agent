"""Hourly cron on the Linux server: drop screenshots older than an hour, keep all text.

Image files are deleted. Images inside Claude transcripts become a short text block, but only once the
whole transcript has been idle for an hour, so a running session's file is never rewritten.
  python -m kvm.purge [--dry-run]
"""
import os, re, shutil, sys, time
from pathlib import Path

AGE = 3600
LIMIT = 50  # % of the disk
IMAGE = re.compile(rb'\{"type":"image","source":\{"type":"base64"[^{}]*\}\}')
READ = re.compile(rb'(?<="file":\{"base64":")[A-Za-z0-9+/=]+(?=","type":"image/)')  # the Read tool's own copy
GONE = b'{"type":"text","text":"[screenshot purged after 1h]"}'


def old(path):
    return path.stat().st_mtime < time.time() - AGE


def is_open(path):
    for fd in Path("/proc").glob("[0-9]*/fd/*"):
        try:
            if fd.samefile(path):
                return True
        except OSError:
            pass
    return False


def strip(path, dry):
    """Returns bytes saved. Swaps in the stripped copy only if nobody touched the original meanwhile."""
    before, tmp = path.stat(), path.with_suffix(".purge")
    try:
        with open(path, "rb") as src, open(os.devnull if dry else tmp, "wb") as dst:
            saved = before.st_size - sum(dst.write(READ.sub(b"", IMAGE.sub(GONE, line))) for line in src)
        now = path.stat()
        if dry or not saved:
            return saved
        if (now.st_size, now.st_mtime_ns) != (before.st_size, before.st_mtime_ns) or is_open(path):
            return 0
        shutil.copystat(path, tmp)  # keep mtime: Claude sorts and expires sessions by it
        os.replace(tmp, path)
        return saved
    finally:
        tmp.unlink(missing_ok=True)


def purge(projects, tmp, dry=False):
    os.umask(0o077)
    files = [f for root, pattern in ((projects, "*/*/tool-results/*"), (tmp, "kvm-document-*/*"), (tmp, "kvm-*"))
             for f in root.glob(pattern) if f.suffix in (".png", ".jpg", ".webp") and f.is_file() and old(f)]
    freed = sum(f.stat().st_size for f in files)
    if not dry:
        for f in files:
            f.unlink()
    text = sum(strip(f, dry) for f in projects.rglob("*.jsonl") if old(f))
    return len(files), freed, text


if __name__ == "__main__":
    n, freed, text = purge(Path.home() / ".claude/projects", Path("/tmp"), "--dry-run" in sys.argv)
    disk = shutil.disk_usage("/")
    used = 100 * disk.used / disk.total
    print(f"{time.strftime('%F %T')} {n} files {freed / 1e6:.0f}MB, transcripts {text / 1e6:.0f}MB, disk {used:.0f}%"
          + (f" OVER {LIMIT}% LIMIT" if used > LIMIT else ""))
