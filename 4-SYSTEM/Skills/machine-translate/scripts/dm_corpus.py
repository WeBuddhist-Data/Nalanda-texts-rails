#!/usr/bin/env python3
"""dm_corpus.py — run dm_translate.py over the whole corpus, in parallel and in shards.

The unit of work is one source text. Each text is translated by one worker at a
time (its blocks, then its headings), so every text keeps one append-only
ledger and nothing is ever written to by two processes. Re-running is resuming:
dm_translate.py skips every block and heading already in a text's ledger.

Parallelism has two levels, and their product is what the server sees:

  --shards N --shard i   splits the corpus into N fixed, size-balanced slices, so
                         N separate sessions (terminals, machines) can each run
                         one slice without overlapping.
  --workers W            texts translated at once inside one session.

Keep shards x workers <= 8. Measured 2026-12-19 with an API key: 4 calls at once
gave 28 calls/min, 8 gave 35, 16 gave 40 with every call taking twice as long.
The server's throughput (about 22,000 source characters a minute) is shared, so
more than about 8 concurrent calls only makes each call slower.

A lock file per text (work/locks/<stem>.lock) stops two runs translating the
same text even if two sessions are started on the same shard by mistake.

Needs DHARMAMITRA_API_KEY in the environment. Without a key the public endpoint
allows about 400 calls a day and must not be called in parallel, so the driver
refuses to start unless --public is given, and then runs one worker.

Usage (from the vault root):
  python3 4-SYSTEM/Skills/machine-translate/scripts/dm_corpus.py --plan
  python3 4-SYSTEM/Skills/machine-translate/scripts/dm_corpus.py --set root --shards 2 --shard 0 --workers 4
  python3 4-SYSTEM/Skills/machine-translate/scripts/dm_corpus.py --set root --only Va_3CEd_,Na_3CAN --workers 2
  python3 4-SYSTEM/Skills/machine-translate/scripts/dm_corpus.py --status
"""
import argparse
import importlib.util
import datetime as _dt
import json
import os
import pathlib
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

HERE = pathlib.Path(__file__).resolve().parent
DM = HERE / "dm_translate.py"
SETS = {
    "root": ["1-SOURCES/Text"],
    "commentary": ["1-SOURCES/Commentaries"],
    "all": ["1-SOURCES/Text", "1-SOURCES/Commentaries"],
}
_spec = importlib.util.spec_from_file_location("dm_translate", DM)
dm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(dm)  # same parser as the translator, so counts agree
MAX_CONCURRENCY = 8


def sources(set_name, only):
    files = []
    for d in SETS[set_name]:
        files += sorted(pathlib.Path(d).glob("*.md"))
    if only:
        want = {w.strip().removesuffix(".md") for w in only.split(",") if w.strip()}
        files = [f for f in files if f.stem in want]
        missing = want - {f.stem for f in files}
        if missing:
            sys.exit(f"not found in --set {set_name}: {', '.join(sorted(missing))}")
    return files


def shard_of(files, n):
    """Deterministic size-balanced split: largest file first, to the lightest shard.

    Ties are broken by name, so the same corpus always gives the same shards and
    two sessions never get the same text.
    """
    shards = [[] for _ in range(n)]
    load = [0] * n
    for f in sorted(files, key=lambda f: (-f.stat().st_size, f.name)):
        i = min(range(n), key=lambda k: (load[k], k))
        shards[i].append(f)
        load[i] += f.stat().st_size
    return [sorted(s) for s in shards], load


def counts(src, track, tag):
    """(blocks done, blocks total, headings done, headings total) from the ledger."""
    _, units = dm.parse_source(src)
    blocks = {u["id"] for u in units if u["kind"] == "block" and u["id"]}
    heads = {u["id"] for u in units if u["kind"] == "heading" and u["id"]}  # title included
    done_b, done_h = set(), set()
    ledger = track / "work" / f"{src.stem}-{tag}.jsonl"
    if ledger.exists():
        for line in ledger.read_text(encoding="utf-8").split("\n"):
            if line.strip():
                r = json.loads(line)
                if r.get("kind") in ("text", "sent"):
                    continue  # compact-ledger payload records (dm_translate.LedgerWriter)
                (done_h if r.get("kind") == "heading" else done_b).add(r["block_id"])
    return len(blocks & done_b), len(blocks), len(heads & done_h), len(heads)


def _is_corpus_run(pid):
    """True if pid is still a dm_corpus.py driver (pids get reused after a run dies)."""
    try:
        out = subprocess.run(["ps", "-o", "command=", "-p", str(pid)],
                             capture_output=True, text=True, timeout=10).stdout
    except Exception:  # noqa: BLE001 — cannot tell: assume it is live
        return True
    return "dm_corpus" in out


class Lock:
    """An O_EXCL lock file holding our pid; a lock left by a dead process is taken over."""

    def __init__(self, path):
        self.path, self.held = path, False

    def acquire(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, str(os.getpid()).encode())
                os.close(fd)
                self.held = True
                return True
            except FileExistsError:
                try:
                    pid = int(self.path.read_text().strip() or 0)
                    os.kill(pid, 0)
                    if not _is_corpus_run(pid):
                        raise ProcessLookupError  # pid reused by another program: stale
                    return False  # a live process holds it
                except (ValueError, ProcessLookupError):
                    self.path.unlink(missing_ok=True)  # stale: its process is gone
                except PermissionError:
                    return False
        return False

    def release(self):
        if self.held:
            self.path.unlink(missing_ok=True)
            self.held = False


def run_text(src, args, track, log_dir, print_lock):
    lock = Lock(track / "work" / "locks" / f"{src.stem}.lock")
    if not lock.acquire():
        return src, "skipped (locked by another run)", 0.0
    t0 = time.time()
    log = log_dir / f"{src.stem}.log"
    try:
        base = [sys.executable, str(DM), "--source", str(src), "--lang", args.lang,
                "--out", str(track)]
        if args.public:
            base += ["--sleep", "4"]
        if args.heading_style:
            base += ["--heading-style", args.heading_style]
        results = []
        for extra in ([], ["--headings"]):
            with log.open("a", encoding="utf-8") as fh:
                fh.write(f"\n===== {_dt.datetime.now().isoformat(timespec='seconds')} "
                         f"{' '.join(extra) or 'blocks'}\n")
                fh.flush()
                rc = subprocess.run(base + extra, stdout=fh, stderr=subprocess.STDOUT).returncode
            results.append(rc)
        b, bt, h, ht = counts(src, track, args.tag)
        state = "done" if (b == bt and h == ht and not any(results)) else "partial"
        msg = f"{state}: {b}/{bt} blocks, {h}/{ht} headings" + (
            f" (exit codes {results})" if any(results) else "")
        return src, msg, time.time() - t0
    finally:
        lock.release()


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--set", default="all", choices=SETS, help="which sources (default all)")
    p.add_argument("--only", default=None, help="comma-separated source stems")
    p.add_argument("--lang", default="english")
    p.add_argument("--tag", default="en")
    p.add_argument("--track", default="3-TRANSFORMATIONS/Translations/Dharmamitra/en")
    p.add_argument("--heading-style", default=None,
                   help="passed to dm_translate.py --heading-style (default: its HEADING_STYLE)")
    p.add_argument("--shards", type=int, default=1, help="number of slices the corpus is split into")
    p.add_argument("--shard", type=int, default=0, help="which slice this session runs (0-based)")
    p.add_argument("--workers", type=int, default=4, help="texts at once in this session")
    p.add_argument("--public", action="store_true",
                   help="no API key: run one worker against the public daily quota")
    p.add_argument("--plan", action="store_true", help="show the shards and exit; no calls")
    p.add_argument("--status", action="store_true", help="report progress from the ledgers; no calls")
    args = p.parse_args()

    if not pathlib.Path("1-SOURCES").is_dir():
        sys.exit("run from the vault root (the folder holding 1-SOURCES/)")
    track = pathlib.Path(args.track)
    files = sources(args.set, args.only)
    if not 0 <= args.shard < args.shards:
        sys.exit("--shard must be between 0 and --shards - 1")
    shards, load = shard_of(files, args.shards)

    if args.plan:
        for i, s in enumerate(shards):
            print(f"shard {i}: {len(s):3d} texts, {load[i] / 1e6:6.1f} MB of source")
        print(f"\n{len(files)} texts in --set {args.set}. Keep shards x workers <= {MAX_CONCURRENCY}.")
        return

    if args.status:
        tot = [0, 0, 0, 0]
        done_texts = 0
        for f in shards[args.shard] if args.shards > 1 else files:
            c = counts(f, track, args.tag)
            tot = [a + b for a, b in zip(tot, c)]
            done_texts += c[0] == c[1] and c[2] == c[3]
        print(f"texts complete : {done_texts}/{len(shards[args.shard] if args.shards > 1 else files)}")
        print(f"blocks         : {tot[0]}/{tot[1]}  ({100 * tot[0] / max(1, tot[1]):.1f}%)")
        print(f"headings       : {tot[2]}/{tot[3]}")
        return

    if not os.environ.get("DHARMAMITRA_API_KEY", "").strip():
        if not args.public:
            sys.exit("DHARMAMITRA_API_KEY is not set. Without a key the public endpoint allows "
                     "about 400 calls a day and must not be called in parallel; pass --public "
                     "to run one worker against it anyway.")
        args.workers = 1
    if args.shards * args.workers > MAX_CONCURRENCY:
        print(f"warning: {args.shards} shards x {args.workers} workers = "
              f"{args.shards * args.workers} concurrent calls; above {MAX_CONCURRENCY} each call "
              f"only gets slower.", file=sys.stderr)

    mine = shards[args.shard]
    todo = [f for f in mine if (lambda c: c[0] < c[1] or c[2] < c[3])(counts(f, track, args.tag))]
    log_dir = track / "work" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    print(f"shard {args.shard}/{args.shards}: {len(mine)} texts, {len(todo)} with work left; "
          f"{args.workers} worker(s); logs in {log_dir}", flush=True)

    print_lock = threading.Lock()
    t0 = time.time()
    finished = 0
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
        futs = [ex.submit(run_text, f, args, track, log_dir, print_lock) for f in todo]
        for fut in as_completed(futs):
            src, msg, el = fut.result()
            finished += 1
            print(f"[{finished}/{len(todo)}] {src.stem}: {msg} in {el / 60:.1f} min "
                  f"(elapsed {(time.time() - t0) / 3600:.2f} h)", flush=True)
    print("finished this pass. Run the same command again to resume anything partial; "
          "then dm_verify.py to check the track.")


if __name__ == "__main__":
    main()
