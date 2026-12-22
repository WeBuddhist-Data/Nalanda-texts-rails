---
title: "DharmaMitra zero-shot English — about this track"
track_type: machine-baseline
target_language: english
lang_tag: en
generator: dharmamitra cat-translate v1
endpoint: https://dharmamitra.org/api-search/cat-translate/v1/translate
rails_used: none
termbase: none
status: draft
seeded: 2026-12-19
---

# DharmaMitra zero-shot English — about this track

A **machine baseline** of the whole Nālandā corpus in English: every root text in `1-SOURCES/Text/` (442) and every commentary in `1-SOURCES/Commentaries/` (121), translated from the Tibetan by DharmaMitra's `cat-translate` model with no human in the loop.

It is **not** a rails-governed translation track:

- Nothing here passed through `2-RAILS/`: no verse-context package, no bilingual glossary, no termbase, no human review.
- It does not meet the translation-track contract in [`../../../About Transformations.md`](../../../About%20Transformations.md) (no `requirements.md`, `termbase.md` or `audience.md`).
- Every file is `track_type: machine-baseline`, `rails_used: none`, `status: draft`. No file may be marked `complete`, and no other transformation may cite one.

It is also not in `2-RAILS/`. The rails are descriptive: they compile what the human sources say, and every claim cites one. Machine output is a choice made by a model, not an attestation, so it belongs here. Its renderings can still reach the rails the sanctioned way: as one input to `bilingual-glossary` (Phase 1), where they are weighed against the human translations.

## What it is for

- A first English reading of texts that have no English translation in the vault.
- A comparison baseline for judging a rails-governed translation.
- A source of candidate renderings for `2-RAILS/Bilingual-Glossaries/`.

Fluency is what a machine baseline does best and accuracy what it does worst. Read it against the Tibetan, which is transcluded above every block.

## What is in this folder

| Path | What it is |
|---|---|
| `<source stem>-en.md` | One translation per source text, named after the Tibetan file (`Na_3CAN.md` → `Na_3CAN-en.md`). The vault's linter, parser and uploader find the source from this name. |
| `style.md` | The instruction sent verbatim to the API with every block. Edit it, never the script, to change how blocks are translated. |
| `context-header.md` | A work-neutral preamble sent with every call. Each call also gets a `Work:` line naming its own text and author. |
| `work/<source stem>-en.jsonl` | The append-only ledger for one text: one record per block and per heading, holding the source, the translation, the batch it came in, timings, and a reference to exactly what was sent (context, style, endpoint). It is the audit trail and the resume point. Never edit it by hand. |
| `work/logs/<source stem>.log` | The run log for one text. |
| `work/verify-report.json` | The latest output of `dm_verify.py`. |
| `work/locks/` | Lock files that stop two runs translating the same text; empty when nothing is running. |

## The shape of a translated file

```markdown
---
title: A Commentary on the Vajra Song of Vajrāsana     # translated from the Tibetan title
root_text: 1-SOURCES/Commentaries/At_3CFi_.md
track_type: machine-baseline
status: draft
…
---

# A Commentary on the Vajra Song of Vajrāsana ^0

## The Meaning of the Introduction ^I-0

![[At_3CFi_#^I-2]]

To her whose turbulent waves of birth and so forth
Dispel the sufferings of existence,
And who, through compassion, fulfills hopes like a wish-fulfilling jewel—
To that Venerable Tārā, I prostrate. ^I-2
```

- Every block and heading ID of the Tibetan source appears exactly once, in source order, and nothing else does. That alignment is what lets the file be uploaded, checked and cited.
- The Tibetan block is transcluded above its translation, so the two can always be read side by side and the Tibetan never goes stale.
- A block not yet translated shows as `*[not yet translated]* ^id`, never as a gap.
- The frontmatter records the model, endpoint, batching, both style instructions, and how many blocks, headings and the title are done.

## How it was made

Script: `4-SYSTEM/Skills/machine-translate/scripts/dm_translate.py`, driven over the corpus by `dm_corpus.py` and checked by `dm_verify.py` (procedure in the `machine-translate` skill, Engine 2). The settings come from measurements of the API made on 2026-12-19:

| Setting | Value | Why |
|---|---|---|
| Blocks per call | up to 10, and up to 1,200 Tibetan characters, never across a heading | Batches of this size kept their segment markers in every test. Larger ones were cut off or failed. |
| Segment markers | `§1 … §n` | The model kept `§` markers; it dropped `[[n]]`, `<sN>` and `N.` markers in every test. |
| A batch whose markers come back wrong | Re-sent one block per call. A verse batch is accepted instead when it returns one paragraph per stanza with every stanza's line count exact. | Alignment is never guessed. For prose, line counts prove nothing, so prose always goes one by one. |
| Blocks over 1,500 characters (876 in the corpus) | Split at Tibetan sentence ends into parts of at most 1,200 characters, translated one part per call, joined under the block's one ID | Single calls over about 2,000–2,500 characters timed out, were cut off, or failed. |
| Backend errors | A response holding `Error in translation…` is treated as a failed call and retried, never saved | The API returns its own error text with HTTP status 200 for oversized input. |
| Refused blocks | After two refusals of the same block it is re-sent with minimal context, then in smaller parts joined back under its ID, then (for Sanskrit words in Tibetan script) with the tsheg inside each word dropped; the ledger records `rescue` | One block of ordinary length can be refused every time with its usual context. |
| Footnote markers `[^dN]` and `<small>` tags | Taken out of what is sent; the ledger keeps the source as written | They are apparatus, not text to translate. |
| Context | The 3 preceding blocks of the same text, with their translations, up to 3,000 characters | Keeps terminology and register consistent through a text. |
| Headings and title | Up to 20 per call under their own short instruction; the H1 becomes the English `title` | One call per heading was nearly all overhead. |
| Concurrency | At most 8 calls at once, across all sessions | Throughput was about 22,000 Tibetan characters a minute at 8 calls, whatever the batch size; more calls only made each one slower. |

The source is the Tibetan in `1-SOURCES/`, always; no other translation was used as reference. Access uses a DharmaMitra API key read from the `DHARMAMITRA_API_KEY` environment variable. The key is sent only in the request headers: it is not in any file, ledger, log or commit.

## Running, resuming and checking

From the vault root, with `DHARMAMITRA_API_KEY` set:

```bash
# see how the corpus splits into shards (no calls)
python3 4-SYSTEM/Skills/machine-translate/scripts/dm_corpus.py --set root --shards 2 --plan

# run one shard per session; keep shards x workers <= 8
python3 4-SYSTEM/Skills/machine-translate/scripts/dm_corpus.py --set root --shards 2 --shard 0 --workers 4
python3 4-SYSTEM/Skills/machine-translate/scripts/dm_corpus.py --set root --shards 2 --shard 1 --workers 4

# progress, from the ledgers (no calls)
python3 4-SYSTEM/Skills/machine-translate/scripts/dm_corpus.py --set all --status

# check the track against the sources (no calls)
python3 4-SYSTEM/Skills/machine-translate/scripts/dm_verify.py --set all
```

Re-running any command resumes it: blocks and headings already in a ledger are skipped. The shards are fixed and size-balanced, so two sessions on different shards never touch the same text, and the lock files stop it even when two sessions are started on the same shard.

To change a rendering, edit `style.md` and re-run the text's affected blocks with `dm_translate.py --source <file> --force --only <ids>`. The newest ledger record wins when the file is rendered.

## The ledgers

The ledgers are kept in git as the audit trail. They use the compact format described in the `machine-translate` skill ("Ledger format v2"). A long string such as the style instruction or the work header is stored once per text. The rolling context of each call is stored as references to the earlier records it quoted, and is rebuilt from them exactly; where it cannot be, it is stored in full. The pilot ledgers were converted from the earlier format with `dm_ledger_compact.py`, which checked every record against the original before replacing a file.

Expected size for the whole corpus: about 330 MB of ledgers and 82 MB of translations on disk, about 62 MB and 30 MB once git has compressed them.

## Checks

`dm_verify.py` passes a text only when its block and heading IDs match the source one for one, nothing is left untranslated, the title and headings are in English, and no Tibetan, transport marker or API error text remains in a translated line. It also counts blocks whose line count differs from the source's. That is a quality note, not an error: the model sometimes reflows lines (four verse lines into five, a prose block into several lines) without losing alignment.

After verification, the next steps are `translation-qa` and `commentary-fact-check` on a sample, and upload only through the `translation-upload` skill, which lints, parses and asks for confirmation before sending anything.

## Run history

| Date | What |
|---|---|
| 2026-12-19 | Limits measured. Pilot: 6 root texts (Va_3CEd_, Na_3C93, Na_3CAN, At_3CGX, Ch_3CCP, Ar_3CBi_) and 3 commentaries (Va_3CE9, At_3CFi_, Bh_3CCG) translated with titles and headings; `dm_verify.py` 9/9 passing. Ledgers converted to the compact format (2.60 MB → 0.69 MB, every record checked); rendered files unchanged. |
| 2026-12-19 | Full root run started (2 shards, 4 workers each). As_3CDn_ stopped at ^1-98, refused by the backend 6 times; the refused-block rescue was added and As_3CDn_ was rerun alone (^1-98 went through in 3 parts). |
| 2026-12-20 | Root run finished: 442 texts, 53,970 of 53,971 blocks, 3,592 headings. 14 refused blocks were rescued, most of them in the Ha_3CF* group. **Known gap (closed later the same day, next row):** Ha_3CFO ^8-9 (a table of Sanskrit noun forms in Tibetan script) is refused with every context and in every part, so it stays `*[not yet translated]*`; the rest of that text was translated with `--only` leaving it out. Five titles came back as only the opening mark ༄༅། (Ar_3CCB, At_3CGL, Na_3C9F, Na_3C9s_, Na_3CAf_) and were retranslated with `--headings --force --only ^0`. `dm_verify.py --set root`: 441/442 passing; the one failure is the Ha_3CFO gap. |
| 2026-12-20 | Ha_3CFO ^8-9 translated: the backend refuses the word བྲྀཀྵཱ་བྷྱཱཾ (*vṛkṣābhyām*) with the tsheg inside it, in any context or size, and takes it written solid. A last rescue step was added that sends short Sanskrit words in Tibetan script without the inner tsheg (`rescue: sanskrit-unspaced`). `dm_verify.py --set root`: 442/442 passing. |
| 2026-12-22 | Commentary run, in progress since 2026-12-20: 116 of 121 commentaries finished and passing `dm_verify.py --set commentary`. Still being translated, so not yet committed: Na_3C9l_, Na_3C9m_, Va_3CE2, Va_3CEC, Va_3CEU. Most stops on the way were dropped connections, resumed from the ledgers. A backend outage on 2026-12-21 was at first taken for refused blocks (Va_3CEC ^2-38, Va_3CEW ^1-1223); `dm_translate.py` now waits outages out, and `dm_corpus.py` takes over a lock whose process ID now belongs to another program. |
| 2026-12-22 | Commentary run finished: the last five texts completed. 121 commentaries, 147,141 blocks, 10,786 headings; 228 long blocks were translated in parts, and 26,374 blocks differ from the source in line count (a quality note, not a failure). `dm_verify.py --set commentary`: 121/121 passing. With the 442 root texts, the whole corpus now has an English baseline. |
