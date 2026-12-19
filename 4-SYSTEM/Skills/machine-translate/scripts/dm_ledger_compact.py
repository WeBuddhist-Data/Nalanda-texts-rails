#!/usr/bin/env python3
"""dm_ledger_compact.py — rewrite dm_translate ledgers in the compact v2 format.

A v1 ledger record carries the full context and style instruction it was sent
with, so most of a ledger is the same strings repeated (the rolling context is
the preceding blocks' own source and translation). v2 stores each long string
once and has every record point at it — see "compact ledger" in dm_translate.py.

The rewrite is lossless and checked: for every ledger, every record of the new
file is expanded back to the v1 shape and compared with the original record,
field by field. A ledger is replaced only if all of them match; otherwise it is
left untouched and reported. The originals are kept as `<name>.jsonl.v1` unless
--no-backup is given. Already-compact ledgers are skipped. No API calls.

    python3 dm_ledger_compact.py <track>/work/*.jsonl
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("dm_translate", HERE / "dm_translate.py")
dm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(dm)

SENT_KEYS = ("context", "style_instruction", "focus", "target_language", "endpoint")
ROLL_SPLIT = "\n\nPreceding blocks of this same document"
PRIOR_ID_RE = re.compile(r"^\[([^\]\n]+)\] source:$", re.M)


def guess_how(ctx, index, cap):
    """Best guess at (header, prior records, glossary hits, cap) for a v1 context.
    The writer checks the guess by rebuilding; a wrong guess only means the
    context is stored as text instead of by reference."""
    header = ctx.split(ROLL_SPLIT, 1)[0]
    if header.startswith("Terminology already fixed"):
        return None
    prior = []
    for bid in PRIOR_ID_RE.findall(ctx):
        cands = [r for (b, _), r in index.blocks.items() if b == bid]
        hit = None
        for r in reversed(cands):
            entry = (f"[{bid}] source:\n{dm.clean_for_api(r['source'])}\n"
                     f"[{bid}] translation already produced for this document:\n{r['translation']}")
            if entry in ctx:
                hit = r
                break
        if hit is None:
            return None
        prior.append(hit)
    return header, prior, [], cap


def compact(path, cap, backup):
    lines = [l for l in path.read_text(encoding="utf-8").split("\n") if l.strip()]
    old = [json.loads(l) for l in lines]
    if any(r.get("kind") in ("text", "sent") or "sent" in r for r in old):
        return "already compact", 0, 0
    tmp = path.with_suffix(".jsonl.tmp")
    tmp.unlink(missing_ok=True)
    w = dm.LedgerWriter(tmp, [])
    for r in old:
        sent = {k: r[k] for k in SENT_KEYS if k in r}
        rec = {k: v for k, v in r.items() if k not in SENT_KEYS}
        if len(sent) == len(SENT_KEYS):
            how = None if r.get("kind") == "heading" else guess_how(sent["context"], w.index, cap)
            rec_keys = list(r.keys())
            rec["sent"] = w.sent_ref(sent["context"], sent["style_instruction"], sent["focus"],
                                     sent["target_language"], sent["endpoint"], how)
            # keep the original key order, with "sent" where "target_language" was
            ordered = {}
            for k in rec_keys:
                if k == "target_language":
                    ordered["sent"] = rec["sent"]
                elif k not in SENT_KEYS:
                    ordered[k] = rec[k]
            rec = ordered
        w.write(rec)
    # check: expand every record and compare with the original
    new = [json.loads(l) for l in tmp.read_text(encoding="utf-8").split("\n") if l.strip()]
    index = dm.LedgerIndex(new)
    back = [dm.expand_record(r, index) for r in new if not dm.is_meta_record(r)]
    if len(back) != len(old) or any(a != b for a, b in zip(back, old)):
        bad = next((i for i, (a, b) in enumerate(zip(back, old)) if a != b), len(back))
        tmp.unlink()
        return f"MISMATCH at record {bad}, left unchanged", 0, 0
    before, after = path.stat().st_size, tmp.stat().st_size
    if backup:
        path.rename(path.with_suffix(".jsonl.v1"))
    tmp.replace(path)
    return "ok", before, after


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ledgers", nargs="+", type=pathlib.Path)
    ap.add_argument("--context-cap", type=int, default=3000,
                    help="the --context-cap the ledgers were written with (default 3000)")
    ap.add_argument("--no-backup", action="store_true", help="do not keep <name>.jsonl.v1")
    args = ap.parse_args(argv)
    tb = ta = 0
    failed = 0
    for p in args.ledgers:
        status, b, a = compact(p, args.context_cap, not args.no_backup)
        tb, ta = tb + b, ta + a
        failed += status.startswith("MISMATCH")
        print(f"{p.name}: {status}" + (f"  {b:,} -> {a:,} bytes" if b else ""))
    if tb:
        print(f"total: {tb:,} -> {ta:,} bytes ({100 * ta / tb:.0f}%)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
