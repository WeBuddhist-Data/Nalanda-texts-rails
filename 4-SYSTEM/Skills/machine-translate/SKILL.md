---
name: machine-translate
description: >
  Produce a zero-shot machine-baseline translation of a block-ID'd source text
  by calling a translation API on small batches of adjacent blocks, threading the
  document's own preceding translations back in as context, and writing a translation
  file whose block IDs match the source exactly.

  Trigger on "machine translate this", "run the baseline translation", "translate this
  with Gemini", "run DharmaMitra on this", "get me a rough translation of this file",
  "translate this into Hindi/Nepali/Mongolian/Vietnamese".

  This is a **baseline**, not a finished translation — it is the starting point a human
  or `translate-commentary` improves, and `translation-qa` grades.
---

# Machine baseline translation, block-ID aligned

Two engines, same contract:

| Engine | Strength | Needs |
|---|---|---|
| 1 — Gemini | Any display language (Hindi, Nepali, Mongolian, Vietnamese, …) | A Google API key |
| 2 — DharmaMitra | Buddhist-domain Tibetan/Sanskrit → English; trained on this literature | Public `cat-translate` API (about 400 calls a day), or an API key in `DHARMAMITRA_API_KEY` for corpus runs |

**Prefer DharmaMitra for Tibetan or Sanskrit into English** — it is trained on exactly
this material and gets technical vocabulary right that a general model paraphrases.
**Use Gemini for every other target language**, where DharmaMitra has no coverage.

**The contract both engines share, and which matters more than the engine choice:**

- **Block IDs are preserved exactly.** The output file's IDs match the source's
  one-for-one. A translation whose IDs drifted cannot be aligned, QA'd, or cited, and
  the damage is invisible until something downstream tries to use it.
- **Small batches of adjacent blocks**, with the document's own preceding
  translations threaded back in as context, so terminology stays consistent across
  the file rather than resetting every call.
- **No termbase is applied here.** Locking terminology is `bilingual-glossary` Phase
  4 plus `zeroshot-translate` / `translate-commentary`. Mixing a termbase into the
  baseline hides which decisions the machine made and which the termbase forced.

---

## Engine 1 — Gemini

Block-ID-aligned batches into any display language.

The sibling of `dharmamitra-translate` for languages DharmaMitra's `cat-translate` endpoint does not serve well or at all. It reuses that skill's parser, context builder and renderer (`dm_translate.py` is imported, not copied), keeps the same per-text append-only ledger and the same track layout. Two things are different, and both are the point:

- **Transport.** Gemini is asked for a JSON object holding one array of lines per block, under a response schema. No marker protocol: the response is split by block *and by line* without guessing.
- **Line parity is enforced, not hoped for.** Every block's line count is checked against its source before it is recorded. A wrong count triggers a solo re-run with the required count stated (up to `--parity-attempts`, default 3). Anything still divergent is recorded with `line_parity: false` and listed in the run report.

The output is a **machine baseline**: `track_type: machine-baseline`, `rails_used: none`, `status: draft`, never cited by any other `3-TRANSFORMATIONS/` output, never promoted past draft by an LLM.

This engine assumes a vault that serves **one text**. A collection vault translating many short texts at once needs corpus drivers this skill does not carry — a title registry and a batch launcher — because its unit of work is the corpus, not the file. Everything Engine 2 states under **Conventions** (track layout, output filename, transclusion layout, the headings flag, preserved frontmatter, the warning in the `note:` key, and publishing via `translation-upload`) applies here unchanged.

---

### Source language and provenance — read this first

**The source is always the Tibetan in `1-SOURCES/Text/`.** `root_text`, `translation_of_text_id` and the segment alignment always point at the Tibetan text, and block `^N` of the output renders block `^N` of the Tibetan.

An existing machine translation may be threaded into the prompt as **reference** with `--reference-track <folder>` (e.g. the DharmaMitra English track). It is recorded on every ledger record (`reference_used`) and in the frontmatter (`reference_translation`), but it is context, not source. **Default is no reference** — a true zero-shot from the Tibetan. The six imported tracks were all produced without a reference.

### Inputs

| Input | Description | Required |
|---|---|---|
| **Source file** | A block-ID'd note under `1-SOURCES/Text/`. Blocks without ` ^<id>` are skipped; headings are handled by `--headings`. | yes |
| **Target language** | A language **label** (`hindi`, `nepali`, `mongolian`, `vietnamese`), not an ISO code. The tag comes from the label table or `--lang-tag`. | yes |
| **Model** | `--model`, default `gemini-3.1-pro-preview`. `--thinking low|medium|high` (default: the model's default). Temperature is left at the model default unless `--temperature` is given. | no |
| **Style instruction** | `<track>/style.md`, seeded per language on first run and read back **verbatim** thereafter as the system prompt, followed by the fixed output contract. Edit the file, never the script. | no |
| **Context header** | `<track>/context-header.md`, a work-neutral preamble; the per-text `Work:` line is derived from each source and appended at call time. | no |
| **Reference track** | `--reference-track`, see above. | no |
| **Glossary** | `<track>/glossary.tsv` (auto-loaded when present) or `--glossary`: `Tibetan term<TAB>rendering` lines; entries whose term occurs in the batch join that call's context as fixed terminology. The four imported tracks carry the name glossaries pinned in the Liturgy vault. | no |
| **Extra frontmatter** | `--extra-fm <file.json>`: keys to seed or override on render. | no |

### Output

```
3-TRANSFORMATIONS/Translations/Gemini/<tag>/
├── about.md                        # what this track is and is not (seeded)
├── style.md                        # system prompt, verbatim (seeded, editable)
├── context-header.md               # work-neutral preamble (seeded, editable)
├── glossary.tsv                    # optional fixed terminology, auto-loaded
├── <source stem>-<tag>.md          # rendered, block-ID aligned, transclusion above each block
└── work/
    └── <source stem>-<tag>.jsonl   # append-only ledger, one record per block / heading
```

Ledger records carry the DharmaMitra fields plus `model`, `model_version`, `thinking`, `temperature`, `line_parity`, `parity_attempts`, `reference_used` and token `usage`. The frontmatter adds `model`, `thinking`, `temperature`, `response_format`, `reference_translation`, `glossary` and `line_parity_failures`, and its `generator` is the model version that actually answered.

#### Seeded style per language

| tag | Script and vocabulary the seed asks for | Mantras | Names |
|---|---|---|---|
| `hi` | Devanagari; Sanskrit-derived Hindi Buddhist vocabulary | Devanagari transliteration of the Sanskrit | Sanskrit names in Devanagari; Tibetan names transliterated |
| `ne` | Devanagari, standard Nepali (not Hindi); Nepal's Buddhist usage | Devanagari | as Hindi, plus forms current in Nepal (गुरु रिन्पोछे, लामा) |
| `mn` | Cyrillic, Khalkha; the Tibetan-derived Mongolian Buddhist lexicon | Cyrillic as recited (Ум мани бадмэ хум) | established Mongolian deity names (Дарь эх, Жанрайсиг, …) |
| `vi` | Vietnamese with diacritics; Sino-Vietnamese Buddhist vocabulary | romanized Sanskrit (Om Mani Padme Hum) | established Vietnamese forms (Quán Thế Âm, Văn Thù, Liên Hoa Sanh) |

---

### Rules

1. **Never write to `1-SOURCES/`.**
2. **Never write into a non-baseline track.** The script refuses a folder that holds a `file_type: translation` file without `track_type: machine-baseline`.
3. **Never guess a split.** A response whose ids or shape do not match the batch is discarded and the batch is re-run one block per call. A block whose line count is wrong is re-run alone. Parity failures are reported, never padded or trimmed by hand.
4. **Every source block ID appears exactly once in the output**, in source order, unaltered.
5. **Source is the Tibetan.** A reference track is context and is recorded as such.
6. **The ledger is append-only.** To change a rendering, edit `style.md` (or add a `glossary.tsv` line) and re-run the block with `--force --only <id>`; the newer record supersedes at render time.
7. **Rate limits are handled, quotas are not fought.** 429s back off; a per-day quota 429 aborts the run at once. The ledger makes any re-run a resume.
8. **Report a partial run as partial.**
9. **Wrathful and exorcistic texts are liturgy.** Safety thresholds are `BLOCK_NONE`; a `finishReason` other than `STOP` is a failed call, retried singly, and reported if it still fails.

---

### Procedure

Scripts live in `4-SYSTEM/Skills/machine-translate/scripts/`. All commands run from the vault root with `GEMINI_API_KEY` in the environment (`source ~/.zshrc`).

#### Step 1 — Confirm inputs, spend nothing

```bash
python3 4-SYSTEM/Skills/machine-translate/scripts/gm_translate.py --source "1-SOURCES/Text/<text>.md" --list
python3 4-SYSTEM/Skills/machine-translate/scripts/gm_translate.py --source "1-SOURCES/Text/<text>.md" --lang <label> --limit 3 --dry-run
```

`--dry-run` prints the exact request bodies so the style and the `Work:` line can be read before a call is made.

#### Step 2 — Pilot, then run

```bash
python3 4-SYSTEM/Skills/machine-translate/scripts/gm_translate.py --source "1-SOURCES/Text/<text>.md" --lang <label> --limit 6
python3 4-SYSTEM/Skills/machine-translate/scripts/gm_translate.py --source "1-SOURCES/Text/<text>.md" --lang <label>
```

Read the pilot back block by block against the Tibetan: line parity, script, mantras transliterated, names consistent, register recitable, imperatives/optatives (`ཤོག`, `གྱུར་ཅིག`) rendered as aspirations. A **systematic** defect means editing `style.md`; a **recurring term-level** error means a line in `glossary.tsv`; then re-run the affected blocks with `--force --only <ids>`.

#### Step 3 — Translate the section headings

```bash
python3 4-SYSTEM/Skills/machine-translate/scripts/gm_translate.py --source "1-SOURCES/Text/<text>.md" --lang <label> --headings
```

All `##` headings go in one JSON call (each is a one-line block, so the parity check applies). A `HEADINGS:` clause narrows the track's `style.md` for the call; the records are `kind: heading` and the renderer puts them into the `##` lines. The H1 is never sent.

#### Step 4 — Verify

```bash
python3 4-SYSTEM/Skills/machine-translate/scripts/gm_verify.py --lang-tag <tag>
```

No API calls: every ledger's parity flags, every rendered file's counts and title, block ids against the Tibetan one for one, and a scan for Tibetan or CJK characters inside translation lines (transclusion lines are skipped). Exit 0 means the track is whole. Also confirm `headings_translated` equals the number of `##` headings.

#### Step 5 — Upload (separate decision)

Never from here. The `translation-upload` skill lints, parses, checks the live root and asks for confirmation before sending. The backend must know the language first (`GET /v2/languages`; `hi`, `mn`, `ne`, `vi` are all registered as of 2026-09-17).

---

### Completion check

- [ ] Target language stated or confirmed; tag matches the backend's language code
- [ ] `--dry-run` request read once; `Work:` line names the text being translated
- [ ] Pilot read back block by block; `style.md` / `glossary.tsv` adjusted if needed
- [ ] Section headings translated with `--headings` and read back
- [ ] `gm_verify.py --lang-tag <tag>` exits 0; `about.md` carries the run history
- [ ] Every source block ID appears exactly once in the rendered file, in source order
- [ ] Frontmatter carries `track_type: machine-baseline`, `rails_used: none`, `status: draft`, and names the model version that answered
- [ ] Nothing under `1-SOURCES/`, `2-RAILS/`, or any other track was modified

---

## Engine 2 — DharmaMitra

Buddhist-domain API for Tibetan/Sanskrit → English.

Translates a source file from `1-SOURCES/` into any target language by calling DharmaMitra's public `cat-translate` endpoint on **a batch of adjacent block IDs** (up to 10 blocks and 1,200 characters) and threading the preceding blocks of the same document back into each call as context, so terminology and register stay coherent across the text. Batched blocks are separated by `§n` marker lines that the model echoes back, and the response is split apart on those markers; each block still gets its own ledger record and its own block ID. The output is a **machine baseline**: raw API output, block-ID aligned, no `2-RAILS/` involvement and no termbase, written to its own track folder and marked `status: draft`. It never touches `1-SOURCES/` and never overwrites a rails-governed or human translation.

Correct output is a track folder whose translation file carries one target-language block per source block ID, in source order, with every block ID preserved exactly and an Obsidian transclusion of the Tibetan block above each one; plus an append-only JSONL ledger recording the exact request behind every line, so any rendering can be traced to the call that produced it.

The failure mode it prevents: silently mixing machine output into the vault's cited translation chain. Everything this skill writes is labelled `track_type: machine-baseline`, `rails_used: none`, and is explicitly ineligible to be cited by any `3-TRANSFORMATIONS/` output or marked `complete`.

The behaviour that is specific to a single-text vault — the default track root, the rendered filename rule, the warning written into the `note:` key, and heading handling — is marked `SINGLE-TEXT VAULT` in `4-SYSTEM/Skills/machine-translate/scripts/dm_translate.py` and summarised under **Conventions** below. A collection vault overrides those four points and leaves the rest.

---

### Conventions (read first)

| Topic | Rule here |
|---|---|
| Track folder | `3-TRANSFORMATIONS/Translations/Dharmamitra/<tag>/` (the Liturgy layout; the old `<tag>-dharmamitra-zeroshot` folders were retired on 2026-09-17). |
| Rendered file | `<source stem>-<tag>.md`, e.g. `bo-སྒྲོལ་མ་ཉེར་གཅིག་ལ་བསྟོད་པ།-en.md`. Never an English slug: the vault linter, parser and uploader derive the source from this filename. |
| Ledger | `work/<source stem>-<tag>.jsonl`, one record per block (and one per translated heading, `kind: heading`). |
| Layout | `--layout transclusion` (default): `![[<source stem>#^<id>]]` above each translated block — the form the vault parser reads the alignment from. `parallel` (blockquote copy) and `translation-only` still exist. |
| Headings | `##` section headings are translated **separately** with `--headings` (one call each, under `HEADING_STYLE`, never batched with verse). Until then the Tibetan heading is reproduced verbatim. The H1 is never machine-translated: it is the work's title from the frontmatter. |
| Frontmatter | What the vault linter expects of `file_type: translation` (`title` in the target language, `root_text`, `language`, `lang_tag`, `category_id`, `license`, `source`, `edition_type`) plus the provenance keys. Keys the renderer cannot know — researched title, backend ids, import provenance (`PRESERVE_FM_KEYS`) — are carried over from the file being overwritten and can be seeded with `--extra-fm <json>`. There is **no separate stamping pass** in this vault. |
| Warning callout | Lives in the frontmatter `note:` key, not in the body — the linter requires every non-transclusion body block to end in a block id. |
| Upload | Never from this skill. See `translation-upload` (`4-SYSTEM/scripts/upload_translation.py`). |

---

### Inputs

| Input | Description | Required |
|---|---|---|
| **Source file** | A block-ID'd file under `1-SOURCES/` — root text or commentary. Every translatable block must end in ` ^<id>`. Blocks without an ID are skipped. | yes |
| **Target language** | A free-form language **label**, not an ISO code: `english`, `german`, `modern chinese`, `hindi`. Passed verbatim to the API as `target_language`. | yes |
| **Source language** | Which `input_*` field the blocks fill: `tibetan` (default), `sanskrit`, `chinese`, `pali`. | no |
| **Style instruction** | Free-form prose read **verbatim** by the API model. Lives at `<track>/style.md`; seeded on first run and human-editable thereafter. | no |
| **Context header** | A work-neutral preamble prepended to every call's `context`; the per-text `Work: <title> (author: …)` line is derived from the source's frontmatter and appended at call time. Lives at `<track>/context-header.md`. | no |
| **Glossary** *(optional)* | A file of `source term<TAB>target rendering` lines. Entries whose source term appears in the current block are added to that call's context. | no |
| **Extra frontmatter** *(optional)* | `--extra-fm <file.json>`: keys to seed or override on render (researched `title`, `text_id`, `imported_from`, …). | no |

If the target language is not stated in the user's request, ask before running. Do not default to English silently.

### Output

```
3-TRANSFORMATIONS/Translations/Dharmamitra/<tag>/
├── about.md                          # what this track is, and what it is not (seeded)
├── style.md                          # the style_instruction sent verbatim (seeded, editable)
├── context-header.md                 # work-neutral preamble (seeded, editable)
├── <source stem>-<tag>.md            # the rendered block-ID-aligned translation
└── work/
    ├── <source stem>-<tag>.jsonl     # append-only ledger: one record per block / heading
    └── extra-fm.json                 # (optional) seeded frontmatter keys
```

### Output file format

````markdown
---
title: Praises to the Twenty-One Tārās            # the work's title in the target language
track: DharmaMitra zero-shot (english)
title_original: སྒྲོལ་མ་ཉེར་གཅིག་ལ་བསྟོད་པ།
language: English
lang_tag: en
file_type: translation
track_type: machine-baseline
root_text: 1-SOURCES/Text/<source stem>.md
translation_of_text_id: <root text_id>
translation_of_edition_id: <root edition_id>
text_id:                                          # this translation's own ids, filled by the uploader
edition_id:
toc_id:
category_id: <copied from the root>
license: public
translator: dharmamitra cat-translate v1
source: https://dharmamitra.org
edition_type: critical
source_language: tibetan
target_language: english
generator: dharmamitra cat-translate v1
endpoint: "https://dharmamitra.org/api-search/cat-translate/v1/translate"
focus: tibetan
context_blocks: 3
batching: "<=3 blocks/call, <=900 src chars, <=6000 payload chars"
style_instruction: "<verbatim string sent to the API>"
rails_used: none
generated: YYYY-MM-DD
blocks_translated: 32
blocks_total: 32
headings_translated: 4
note: Machine baseline — not a rails-governed translation. …
status: draft
---

## <title> ^0

### <translated heading, or the Tibetan heading until --headings has run> ^I-0

![[<source stem>#^I-1]]

<translation line> ^I-1

![[<source stem>#^1-1]]

<translation line 1>
<translation line 2>
<translation line 3>
<translation line 4> ^1-1
````

Rules the render obeys:

- Every source heading keeps its `^N-0` anchor; the H1 carries the frontmatter `title`.
- The block ID sits at the end of the **last line** of its translation — the same position the source uses.
- A block present in the source but absent from the ledger renders as `*[not yet translated]* ^<id>`, never as a silent gap.

One ledger record **per block** (`work/<source stem>-<tag>.jsonl`) — batching never collapses two blocks into one record — holding `block_id`, `heading`, `source`, `translation`, `elapsed_s`, `ts`, `batch_size`, `batch_block_ids` and `batch_fallback`, plus what was sent with it. Heading records add `kind: heading`. Records imported from another vault add a `recut` object (see `4-SYSTEM/scripts/recut_liturgy_import.py`).

**Ledger format v2 (compact, 2026-12-19).** In v1 every record repeated the full `context`, `style_instruction`, `focus`, `target_language` and `endpoint` it was sent with, and the rolling context is mostly the preceding blocks' own source and translation, so a ledger was about 75% repetition. In v2 a record carries `"sent": "s-…"` instead, pointing to a `kind: sent` record (endpoint, focus, target language, a style ref, a context spec) that is written once per distinct call. Long strings (work header, style instruction) are `kind: text` records written once per ledger. The context spec names the header and the prior block records it was built from (`[block_id, hash of source+translation]`), so the exact string sent is rebuilt from the ledger itself; the writer rebuilds every spec before writing and stores the context as text instead whenever the rebuild would differ. Nothing that was sent is lost.

- Read a record back in v1 shape with `dm_translate.expand_record(rec, dm_translate.LedgerIndex(ledger))`. Every reader must skip `kind: text` and `kind: sent` records (`is_meta_record`).
- v1 records are still read unchanged. `dm_ledger_compact.py <ledgers…>` rewrites v1 ledgers into v2. It expands every new record and compares it with the original, field by field, and replaces a ledger only if all match.
- Measured on the 9-text pilot: 2.60 MB → 0.69 MB on disk (26%). In git, which stores objects compressed, 155 KB → 129 KB. For the whole Nālandā corpus that is about 330 MB on disk and about 62 MB in the repository.

---

### Batching

The defaults were set from measurements of the API made on 2026-12-19 (about 250 test calls with an API key). Server throughput was about 22,000 Tibetan characters a minute at 8 concurrent calls **whatever the batch size**, so the batch size is chosen for reliability, not speed.

| Knob | Default | What it bounds |
|---|---|---|
| `--batch` | 10 | Blocks per call. `1` = one call per block. |
| `--batch-max-chars` | 1200 | Tibetan characters in one batch, and the size of each part of a split long block. Batches of up to ~1,200 characters kept their markers in every test; one of ~3,400 was cut off. |
| `--batch-max-lines` | 64 | Source lines in one batch. |
| `--payload-cap` | 6000 | context + style_instruction + source for the whole call. |
| `--split-chars` | 1500 | A block longer than this is translated in parts (see below). |
| `--heading-batch` | 20 | Headings (and the title) per call in `--headings` mode. |
| `--sleep` | 4, or 0 with a key | Seconds between calls. |

A batch is also closed at a **heading boundary** — sections are never mixed.

**Marker protocol.** For a batch of more than one block the source is sent as `§1`, block, `§2`, block, … and a clause asks the model to start each segment's translation with the same `§` line. A marker may come back alone on its line or followed by the segment's first words (`§3 Compendium of Causes`); either way the response is split only if it carries exactly `§1`…`§n`, in order, with nothing before `§1`. The earlier `[[n]]` markers were dropped by the model in every test; so were `<sN>` and `N.`.

**When the markers come back wrong:**

1. A **verse** batch (every block two or more lines) is accepted if the response has exactly one blank-line-separated paragraph per block and every paragraph has exactly its stanza's line count. Recorded as `split_method: verse-blank-lines`.
2. Otherwise — and always for **prose**, where line counts prove nothing — the batch is re-run one block per call (`batch_fallback: true`). Alignment is never guessed.

**Long blocks.** A block over `--split-chars` (876 blocks in the Nālandā corpus, up to 5,651 characters) is cut at Tibetan sentence ends (`།` + space) or line ends into parts of at most `--batch-max-chars`, each part is translated in its own call with the block's context, and the translations are joined under the block's one ID. The record carries `split_parts` and `split_part_chars`. Single calls over about 2,000–2,500 characters timed out, were cut off, or failed.

**Backend errors.** For oversized input the endpoint answers HTTP 200 with `Error in translation: 400 Client Error … /v1/chat/completions` followed by partial output. `call_api` treats any such response as a failed call and retries it; it is never saved as a translation.

**Blocks the backend refuses.** The same refusal can also come back for one particular block of ordinary length (seen: a 1,441-character list-like block of As_3CDn_, sent with 4,759 characters of request in all). Two refusals of the same input end the retries (`BACKEND_REFUSALS`), and `rescue_block` takes over: first the block alone with a minimal context (the work header, no rolling blocks, no glossary); then the block in smaller parts (about a half, then a quarter of its length, at most half of `--batch-max-chars`), cut at Tibetan sentence ends and joined back under its one block ID. A refused multi-block batch is re-sent one block per call, each rescued the same way if refused. The ledger record carries `rescue: minimal-context` or `rescue: split-N` with `split_parts` and `split_part_chars`. Last, if the block holds short Sanskrit words written in Tibetan script (a piece between shads, at most four syllables, carrying a Sanskrit-only mark: ཱ ཾ ཿ ྀ ཱྀ ྂ ྃ), they are sent written solid, with the tsheg inside each word dropped (`sanskrit_unspaced`). Seen: Ha_3CFO ^8-9, a table of the case forms of *vṛkṣa*, where the backend refuses བྲྀཀྵཱ་བྷྱཱཾ every time but takes བྲྀཀྵཱབྷྱཱཾ. Tibetan prose in the same block is left as it is. The ledger records `rescue: sanskrit-unspaced` and the altered input as `sent_input`; the source file is never changed. The run stops at a block only if every step is refused.

**Backend outages are not refusals.** When the error text says the model server itself is unreachable (`HTTPConnectionPool … Max retries exceeded`, `Connection refused`, a 502/503/504), `call_api` waits instead (`BACKEND_DOWN_WAITS`: 1, 2, 5, 10, 10, 15, 15 minutes, about an hour in all) and sends the same input again; these waits use up no retry and never start `rescue_block`. Seen: Va_3CEC ^2-38 and Va_3CEW ^1-1223 on 2026-12-21, both stopped as "rescue failed" during a short outage before this rule existed.

**What is sent.** Footnote (durchen) markers `[^…]` and `<small>` tags are removed from the source sent to the API and from the rolling context. The ledger's `source` keeps the block as written.

**Headings and title.** `--headings` translates the `##`-and-deeper headings and the H1 (the work's title) up to `--heading-batch` per call, under `HEADING_STYLE`. The translated H1 becomes the frontmatter `title` (a title set with `--extra-fm`, or a researched title already in the file, still wins).

---

### Rules

1. **Never write to `1-SOURCES/`.** This skill reads it and nothing more.
2. **Never write into a non-baseline track.** If the target folder already holds a `file_type: translation` file without `track_type: machine-baseline`, stop and report it.
3. **Batch small, and never guess a split.** See Batching.
4. **Every block ID in the source appears exactly once in the output**, in source order, unaltered. Block IDs are never renumbered, merged, or invented.
5. **This output is never cited.** It may not be cited by any other `3-TRANSFORMATIONS/` output and must not be promoted past `status: draft` by an LLM. Its renderings may feed `2-RAILS/Bilingual-Glossaries/` only through `bilingual-glossary` (Phase 1).
6. **`target_language` is a label, never an ISO code** (`"german"`, not `"de"`). The tag (`de`) is used only for folder and file naming.
7. **Do not lower the 90 s timeout.** A Cloudflare cap at 100 s surfaces as HTTP 524.
8. **Without a key, respect the DAILY quota** (400 requests per day, observed 2026-08-27). Count calls, not blocks; `--dry-run` prints the call count without spending any. A daily 429 aborts immediately; short-burst 429s back off 20 s → 180 s. Never run several instances in parallel against the public endpoint.
8a. **With a key** (`DHARMAMITRA_API_KEY`), parallel runs are allowed, through `dm_corpus.py` only, with **at most 8 concurrent calls in total** across every session (shards × workers). More only makes each call slower. One text is only ever translated by one process (fixed shards plus a lock file per text).
8b. **The key lives in the environment only.** It is sent as the `X-API-Key` header and nowhere else: never put it in a file, ledger, log, frontmatter, commit or chat.
9. **The ledger is append-only.** Never hand-edit it. To change a rendering, edit `style.md` and re-run that block with `--force --only <id>`; the newest record wins at render time.
10. **Report a partial run as partial.** `blocks_translated` / `blocks_total` must match reality.

---

### Procedure

All commands run from the vault root.

#### Step 1 — Confirm the inputs (no calls)

```bash
python3 4-SYSTEM/Skills/machine-translate/scripts/dm_translate.py \
  --source "1-SOURCES/Text/<file>.md" --list
```

Check the block count against the vault annex's addressing scheme. Confirm the target language. Confirm the target track folder holds no non-baseline translation.

#### Step 2 — Smoke-test six blocks

```bash
python3 4-SYSTEM/Skills/machine-translate/scripts/dm_translate.py \
  --source "1-SOURCES/Text/<file>.md" --lang <language> --limit 6
```

Six rather than three, so the smoke test exercises two real batches. This seeds `about.md`, `style.md` and `context-header.md` on first run. Read the translations back: line count per block equal to the source's, mantras and names transliterated, register as asked, no marker fallback on most batches. If anything is wrong, edit `<track>/style.md` and re-run the same blocks with `--force`.

#### Step 3 — Run the remaining blocks

```bash
python3 4-SYSTEM/Skills/machine-translate/scripts/dm_translate.py \
  --source "1-SOURCES/Text/<file>.md" --lang <language>
```

Blocks already in the ledger are skipped, so this is also the resume command.

#### Step 3b — Translate the section headings

```bash
python3 4-SYSTEM/Skills/machine-translate/scripts/dm_translate.py \
  --source "1-SOURCES/Text/<file>.md" --lang <language> --headings
```

One call per `##` heading (level ≥ 2) under `HEADING_STYLE`; the H1 is never sent. Read the four-or-so results back: a short label, numeral kept, nothing added. Re-run one with `--headings --force --only <id>` if needed. These become the section titles of the translation's table of contents on upload.

#### Step 4 — Verify the render

1. `blocks_translated == blocks_total` and `headings_translated` equals the number of `##` headings, or state the shortfall.
2. No `*[not yet translated]*` markers, no stray `[[n]]` markers:
   ```bash
   grep -n '\[\[[0-9]\+\]\]\|not yet translated' "3-TRANSFORMATIONS/Translations/Dharmamitra/<tag>/<stem>-<tag>.md" || echo clean
   ```
3. Block IDs match the source one-for-one (headings included):
   ```bash
   diff <(grep -o '\^[A-Za-z0-9-]*$' "1-SOURCES/Text/<file>.md") \
        <(grep -o '\^[A-Za-z0-9-]*$' "3-TRANSFORMATIONS/Translations/Dharmamitra/<tag>/<stem>-<tag>.md") && echo IDS OK
   ```
4. Line parity per block and no Tibetan inside translation lines: `python3 4-SYSTEM/Skills/gemini-translate/scripts/gm_verify.py --lang-tag <tag> --track 3-TRANSFORMATIONS/Translations/Dharmamitra/<tag>` (the checker is generator-agnostic).
5. Re-render at any time without calling the API: `--render-only` (add `--extra-fm work/extra-fm.json` to seed frontmatter keys).

#### Step 5 — Report

Blocks done / total, calls made, headings translated, the track path, the style instruction in force, any batch that fell back to one-block calls, and any block where the API's line count diverged from the source's. Do not mark anything `complete`.

#### Step 6 — Upload (separate decision)

Uploading is outward-facing and is done by the `translation-upload` skill, never from here: it lints, parses, checks the live root and asks for confirmation before sending.

---

### Completion check

- [ ] `--list` block count matches the source's addressing scheme in the vault annex
- [ ] Target language was stated by the user or explicitly confirmed
- [ ] Six-block smoke test read back and `style.md` adjusted if needed
- [ ] Section headings translated with `--headings` and read back
- [ ] Track folder contains `about.md`, `style.md`, `context-header.md`, `<stem>-<tag>.md`, `work/<stem>-<tag>.jsonl`
- [ ] Every source block ID (headings included) appears exactly once in the rendered file, in source order
- [ ] `blocks_translated` / `blocks_total` / `headings_translated` reported honestly
- [ ] Frontmatter carries `track_type: machine-baseline`, `rails_used: none`, `status: draft`, `root_text`, `title` in the target language
- [ ] Nothing under `1-SOURCES/`, `2-RAILS/`, or any other translation track was modified

---

### Corpus run — many texts, in parallel (`dm_corpus.py`)

For a collection vault like this one the unit of work is the corpus. `dm_corpus.py` runs `dm_translate.py` on each text (blocks, then headings and title), one text per worker, and resumes wherever it stopped.

```bash
# 1. no calls: how the set splits into size-balanced shards
python3 4-SYSTEM/Skills/machine-translate/scripts/dm_corpus.py --set root --shards 2 --plan

# 2. pilot a few texts and read them back
python3 4-SYSTEM/Skills/machine-translate/scripts/dm_corpus.py --set all --only Na_3CAN,At_3CFi_ --workers 2

# 3. the run: one command per session, shards x workers <= 8
python3 4-SYSTEM/Skills/machine-translate/scripts/dm_corpus.py --set root --shards 2 --shard 0 --workers 4
python3 4-SYSTEM/Skills/machine-translate/scripts/dm_corpus.py --set root --shards 2 --shard 1 --workers 4

# 4. progress and verification (no calls)
python3 4-SYSTEM/Skills/machine-translate/scripts/dm_corpus.py --set all --status
python3 4-SYSTEM/Skills/machine-translate/scripts/dm_verify.py --set all
```

- `--set root|commentary|all` picks `1-SOURCES/Text/`, `1-SOURCES/Commentaries/` or both.
- The same `--set` and `--shards` must be used by every session of one run, or the shards will not line up.
- Each text's run log is `work/logs/<stem>.log`; a lock file in `work/locks/` marks a text in progress and is removed when it finishes (a lock left by a dead process is taken over).
- The driver refuses to start without `DHARMAMITRA_API_KEY` unless `--public` is given, which forces one worker.

`dm_verify.py` (no calls) passes a text only when every block and heading ID matches the source one for one, nothing is `*[not yet translated]*`, the title and headings are no longer Tibetan, and no Tibetan letters, `§` markers or API error text remain in a translated line. It reports line-count differences separately, as a quality note: the model sometimes reflows lines without losing alignment. It writes `work/verify-report.json` and exits 0 only when every text passes.

Measured scale of the Nālandā corpus (2026-12-19): 41.7 million Tibetan characters (root texts 16.3 million, commentaries 25.4 million), about 32 hours of run time at 8 concurrent calls.

## After this skill

Run `translation-qa` to grade the baseline, and `commentary-fact-check` to check it
against the commentary tradition. Neither should be skipped because the output "reads
well" — fluency is exactly what a machine baseline is best at and accuracy is what it
is worst at.
