#!/usr/bin/env python3
"""dm_verify.py — check a DharmaMitra track against its Tibetan sources. No API calls.

For every source text in the chosen set, checks its rendered translation:

  ids        every block and heading ID of the source appears once, in source
             order, and no other ID appears (the alignment the uploader relies on)
  untranslated  blocks still rendered as "*[not yet translated]*"
  title      the H1 still in Tibetan (the title is translated with the headings)
  headings   ## headings still in Tibetan (``--headings`` not yet run)
  tibetan    Tibetan letters inside a translated line (transclusions skipped)
  markers    a "§n" transport marker left in the translation
  api_error  backend error text saved as a translation
  parity     blocks whose line count differs from the source's (a quality note,
             not an alignment error: the model reflows lines)

Writes <track>/work/verify-report.json and prints a summary. Exit code 0 only
when every checked text passes every check except parity.

Usage (from the vault root):
  python3 4-SYSTEM/Skills/machine-translate/scripts/dm_verify.py --set root
  python3 4-SYSTEM/Skills/machine-translate/scripts/dm_verify.py --only Va_3CEd_ -v
"""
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

SETS = {"root": ["1-SOURCES/Text"], "commentary": ["1-SOURCES/Commentaries"],
        "all": ["1-SOURCES/Text", "1-SOURCES/Commentaries"]}
TIBETAN_RE = re.compile(r"[\u0F00-\u0FFF]")
ID_RE = re.compile(r"[ \t]\^([A-Za-z0-9][A-Za-z0-9._-]*)[ \t]*$")
HARD = ("missing_file", "ids", "untranslated", "title", "headings", "tibetan", "markers", "api_error")


def check(src, track, tag):
    _, units = dm.parse_source(src)
    want = [u["id"] for u in units if u["id"] and (u["kind"] == "block" or u.get("level", 1) >= 1)]
    out = track / f"{src.stem}-{tag}.md"
    res = {"text": src.stem, "file": str(out)}
    if not out.exists():
        res["missing_file"] = True
        return res
    text = out.read_text(encoding="utf-8")
    body = text.split("\n---\n", 1)[1] if text.startswith("---") else text
    lines = body.split("\n")
    got = [m.group(1) for l in lines if not l.startswith("![[") for m in [ID_RE.search(l)] if m]
    if got != want:
        res["ids"] = {"expected": len(want), "found": len(got),
                      "first_difference": next((i for i, (a, b) in enumerate(zip(want, got)) if a != b),
                                               min(len(want), len(got)))}
    res["untranslated"] = sum("*[not yet translated]*" in l for l in lines)
    heads, tib, marks, errs = [], [], 0, 0
    for l in lines:
        s = l.strip()
        if not s or s.startswith("![["):
            continue
        if s.startswith("#"):
            level = len(s) - len(s.lstrip("#"))
            if TIBETAN_RE.search(s):
                if level == 1:
                    res["title"] = "untranslated"
                else:
                    m = ID_RE.search(s)
                    heads.append(m.group(1) if m else s[:30])
            continue
        if TIBETAN_RE.search(s):
            m = ID_RE.search(s)
            tib.append(m.group(1) if m else s[:40])
        if dm.MARKER_RE.match(s) or dm.MARKER_INLINE_RE.search(s):
            marks += 1
        if dm.API_ERROR_RE.search(s):
            errs += 1
    res["headings"], res["tibetan"], res["markers"], res["api_error"] = len(heads), len(tib), marks, errs
    if tib:
        res["tibetan_examples"] = tib[:5]
    # parity, from the ledger (newest record per block)
    ledger = track / "work" / f"{src.stem}-{tag}.jsonl"
    if ledger.exists():
        latest = {}
        for line in ledger.read_text(encoding="utf-8").split("\n"):
            if line.strip():
                r = json.loads(line)
                if r.get("kind") not in ("heading", "text", "sent"):
                    latest[r["block_id"]] = r
        res["parity"] = sum(len(r["translation"].split("\n")) != len(r["source"].split("\n"))
                            for r in latest.values())
        res["split_blocks"] = sum(1 for r in latest.values() if r.get("split_parts"))
    for k in ("untranslated", "headings", "tibetan", "markers", "api_error"):
        if not res[k]:
            del res[k]
    return res


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--set", default="all", choices=SETS)
    p.add_argument("--only", default=None, help="comma-separated source stems")
    p.add_argument("--track", default="3-TRANSFORMATIONS/Translations/Dharmamitra/en")
    p.add_argument("--tag", default="en")
    p.add_argument("-v", "--verbose", action="store_true", help="print every failing text")
    args = p.parse_args()

    track = pathlib.Path(args.track)
    files = [f for d in SETS[args.set] for f in sorted(pathlib.Path(d).glob("*.md"))]
    if args.only:
        want = {w.strip() for w in args.only.split(",")}
        files = [f for f in files if f.stem in want]
    results = [check(f, track, args.tag) for f in files]
    failing = [r for r in results if any(k in r for k in HARD)]
    summary = {k: sum(1 for r in results if k in r) for k in HARD}
    report = {"set": args.set, "texts": len(results), "passing": len(results) - len(failing),
              "texts_with_problem": summary,
              "parity_blocks": sum(r.get("parity", 0) for r in results),
              "split_blocks": sum(r.get("split_blocks", 0) for r in results),
              "failing": failing}
    (track / "work").mkdir(parents=True, exist_ok=True)
    (track / "work" / "verify-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"texts passing : {report['passing']}/{report['texts']}")
    for k, v in summary.items():
        if v:
            print(f"  {k:12s}: {v} text(s)")
    print(f"line-count differences (quality note): {report['parity_blocks']} block(s)")
    print(f"long blocks translated in parts      : {report['split_blocks']}")
    if args.verbose:
        for r in failing:
            print(json.dumps(r, ensure_ascii=False))
    print(f"report: {track / 'work' / 'verify-report.json'}")
    sys.exit(0 if not failing else 1)


if __name__ == "__main__":
    main()
