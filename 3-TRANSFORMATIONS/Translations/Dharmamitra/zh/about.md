---
title: "DharmaMitra zero-shot Chinese — about this track"
track_type: machine-baseline
target_language: modern chinese
lang_tag: zh
generator: dharmamitra cat-translate v1
endpoint: https://dharmamitra.org/api-search/cat-translate/v1/translate
rails_used: none
termbase: none
status: draft
seeded: 2026-12-20
---

# DharmaMitra zero-shot Chinese — about this track

A **machine baseline** of the Nālandā root texts and commentaries in modern Chinese (simplified characters): every root text in `1-SOURCES/Text/` (442), and the commentaries in `1-SOURCES/Commentaries/` (121), translated from the Tibetan by DharmaMitra's `cat-translate` model with no human in the loop. It is the Chinese sibling of [`../en/about.md`](../en/about.md) and was made with the same scripts and settings; only what differs is spelled out here.

It is **not** a rails-governed translation track:

- Nothing here passed through `2-RAILS/`: no verse-context package, no bilingual glossary, no termbase, no human review.
- It does not meet the translation-track contract in [`../../../About Transformations.md`](../../../About%20Transformations.md) (no `requirements.md`, `termbase.md` or `audience.md`).
- Every file is `track_type: machine-baseline`, `rails_used: none`, `status: draft`. No file may be marked `complete`, and no other transformation may cite one.

Its renderings can reach the rails only the sanctioned way: as one input to `bilingual-glossary` (Phase 1), weighed against the human translations.

## What it is for

- A first Chinese reading of texts that have no Chinese translation in the vault.
- A comparison baseline for judging a rails-governed Chinese translation.
- A source of candidate renderings for a Tibetan–Chinese bilingual glossary.

Fluency is what a machine baseline does best and accuracy what it does worst. Read it against the Tibetan, which is transcluded above every block.

## What is in this folder

| Path | What it is |
|---|---|
| `<source stem>-zh.md` | One translation per source text, named after the Tibetan file (`Na_3CAN.md` → `Na_3CAN-zh.md`). Same shape as the English files: every source block and heading ID once, in order, with the Tibetan transcluded above each block. |
| `style.md` | The instruction sent verbatim to the API with every block (simplified characters, Chinese-canon terminology, established Chinese forms of Indian names, verse kept line for line). Since 2026-12-22 it also forbids Tibetan script in the output; all commentaries are made with this version. |
| `style-root-run.md` | `style.md` as it stood for the root run, without the Tibetan-script sentence. Kept for the record; not used by any script. |
| `heading-style.md` | The instruction for headings and titles. Without it the default heading instruction gave traditional characters (金剛亥母度母讚); with it, simplified (金刚亥母度母赞). Passed with `--heading-style`. |
| `style-no-tibetan.md` | The root run's instruction plus one sentence forbidding Tibetan script; now identical to `style.md`. Used for the 57 blocks re-translated on 2026-12-21 (see Run history); the ledger records which instruction each block was sent with. |
| `context-header.md` | The work-neutral preamble, identical to the English track's. |
| `work/<source stem>-zh.jsonl` | The append-only ledger per text (compact format v2). The audit trail and the resume point. Never edit it by hand. |
| `work/logs/`, `work/verify-report.json`, `work/corpus-run.log` | Run logs, the latest `dm_verify.py` output, and the driver's log. |

## How it was made

Script and settings as in the English track (batches of up to 10 blocks / 1,200 characters, `§` markers, long blocks split at sentence ends, 3 blocks of rolling context, headings in batches of 20, refused-block rescue). Differences:

| Setting | Value |
|---|---|
| Target language | `--lang "modern chinese"` (tag `zh`) |
| Instructions | `style.md` and `heading-style.md` above |
| Concurrency | 8 calls for the first minutes, then 4 calls while the English commentary run used the other 4 (at most 8 at once across all sessions) |
| Branch | Made on `dharmamitra-zero-shot-zh`, in a separate worktree, so it never touched the English run's files |

The source is the Tibetan in `1-SOURCES/`, always; no other translation was used as reference. Access uses a DharmaMitra API key read from the `DHARMAMITRA_API_KEY` environment variable. The key is sent only in the request headers: it is not in any file, ledger, log or commit.

## Running, resuming and checking

From the vault root, with `DHARMAMITRA_API_KEY` set:

```bash
T=3-TRANSFORMATIONS/Translations/Dharmamitra/zh
python3 4-SYSTEM/Skills/machine-translate/scripts/dm_corpus.py --set root --workers 4 \
  --lang "modern chinese" --tag zh --track $T --heading-style "$(cat $T/heading-style.md)"
python3 4-SYSTEM/Skills/machine-translate/scripts/dm_corpus.py --set root --tag zh --track $T --status
python3 4-SYSTEM/Skills/machine-translate/scripts/dm_verify.py --set root --tag zh --track $T
```

For the commentaries, use `--set commentary` in place of `--set root`.

Re-running resumes: blocks and headings already in a ledger are skipped. To re-translate particular blocks, use `dm_translate.py --source <file> --lang "modern chinese" --out $T --force --only <ids>` (add `--style-file $T/style-no-tibetan.md` if Tibetan script leaks into the output). The newest ledger record wins when the file is rendered.

## Checks

`dm_verify.py --set root --tag zh`: **442/442 passing**. IDs match the sources one for one, nothing is untranslated, titles and headings are translated, and no Tibetan script, transport marker or API error text remains in a translated line. 1,084 blocks differ in line count from the source (a quality note, not an error) and 648 long blocks were translated in parts.

Known quality notes:

- The model renders seed syllables and mantras in several ways: IAST only, Chinese transliteration only, or both (“唵 …”（oṃ …）). This varies within and between texts.
- No block was refused by the backend in this run, so no ledger record carries `rescue`.
- `dm_verify.py` checks for Tibetan script and API errors, not for model commentary in Chinese or English. One such leak was found by a separate scan (see Run history); a sample review is still advisable before any use.

After verification, the next steps are `translation-qa` and `commentary-fact-check` on a sample, and upload only through the `translation-upload` skill.

## Run history

| Date | What |
|---|---|
| 2026-12-20 | Pilot: Na_3CA1, Va_3CE0, Ch_3CCP translated; `dm_verify.py` 3/3 passing, no line-count differences. Titles and headings came back in traditional characters, so `heading-style.md` was added and the pilot headings re-translated with `--headings --force`. |
| 2026-12-20 | Full root run started in the main checkout, then stopped after about 190 blocks and moved to branch `dharmamitra-zero-shot-zh` in its own worktree, so as not to clash with the English run. Restarted at 20:40 with 4 workers alongside the English commentary run. |
| 2026-12-21 | Root run finished (two passes): 442 texts, 53,971/53,971 blocks, 3,592/3,592 headings. `dm_verify.py`: 415/442 passing. 57 blocks in 27 texts kept Tibetan script, mostly as a gloss in brackets after a transliterated syllable (hrīḥ（ཧྲཱིཿ）) or a reproduced Tibetan title. A separate scan found that Na_3CA6 ^8-6 had come back as about 22,000 characters, mostly the model's own English working notes on how to render mantras; it was among the 57. All 57 were re-translated with `style-no-tibetan.md` (`--force --only`); Na_3C9N ^1-4 needed one more try. `dm_verify.py --set root --tag zh`: 442/442 passing. |
| 2026-12-22 | Commentary run started (121 texts, 4 workers) after a two-text pilot, As_3CDh_ and Di_3CEh_. It stopped at 09:11 when the session that launched it ended, and was restarted at 16:38. First 14 finished commentaries committed, all passing `dm_verify.py`. Ar_3CBb_ is finished but held back: ^14-10 and ^14-11 kept Tibetan script. The run is still going. |
| 2026-12-23 | Commentary run finished at 08:04: 121/121 texts, 147,141 blocks, 10,786 headings. |
| 2026-12-24 | `dm_verify.py` found Tibetan script in 23 commentaries, mostly one to three blocks each. Those blocks were retranslated, several of them more than once. Two of them (Bh_3CCD ^3-538, Va_3CEJ ^3-220) also held the model's English working notes, now gone; a scan of all commentaries and root texts found no others. Bh_3CCD ^3-538 repeatedly rendered *drang ba'i don* as 了义 (the opposite sense) and was retried until it read 不了义. Final check: 120/121 passing. As_3CDx_ ^3-5 still fails because it quotes the Tibetan word it defines; left as is. |
