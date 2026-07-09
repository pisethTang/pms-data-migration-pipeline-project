# PMS Data Migration Pipeline

A reproducible, evidence-based data-cleaning pipeline that takes a messy legacy Practice Management System (PMS) client export and prepares it for import into splose.

The pipeline is deliberately broken into small, sequential scripts. Each script focuses on one field or one class of problem, prints the evidence it found, and writes its output to the `output/` folder so the next step can pick it up.

---

## What it does

Real legacy PMS exports are messy: dates in mixed formats, phone numbers with spaces and brackets, Medicare numbers with dashes, states written five different ways, duplicate clients entered months apart, and placeholder text like `N/A` where there should be a blank.

This pipeline:

1. Generates a realistic messy export (so the whole thing is reproducible without customer data).
2. Profiles the data so you can see the scale of each problem before cleaning it.
3. Cleans fields in dependency order: IDs/names/DOB → phone → Medicare → categoricals → email.
4. Validates structurally (Australian Medicare checksum, AU phone number classification, DOB ambiguity detection).
5. Flags every row that still needs human review instead of silently guessing.
6. Produces two final deliverables:
   - `output/clean_import_ready.csv` — rows that pass every check, mapped to splose's Client import schema.
   - `output/migration_review_report.csv` — every flagged row, with the exact evidence for why it was flagged.

---

## Project structure

```text
.
├── main.py                         # Runs the full pipeline end-to-end
├── generate_initial_mock_data.py   # Step 1: create messy legacy export
├── explore_data.py                 # Step 2: profile the mess
├── clean_id_name_dob.py            # Step 3: IDs, names, DOB parsing
├── clean_phone.py                  # Step 4: AU phone normalisation
├── clean_medicare.py               # Step 5: Medicare validation
├── clean_categoricals.py           # Step 6: state, privacy consent, archived flag
├── clean_email.py                  # Step 7: multi-value email handling
├── finalize_and_report.py          # Step 8: dedup, schema mapping, deliverables
├── output/                         # All CSV inputs and outputs live here
│   ├── mock_legacy_export.csv
│   ├── step3_partial_clean.csv
│   ├── step4_partial_clean.csv
│   ├── step5_partial_clean.csv
│   ├── step6_partial_clean.csv
│   ├── step7_partial_clean.csv
│   ├── clean_import_ready.csv
│   └── migration_review_report.csv
├── pyproject.toml
└── README.md
```

---

## Requirements

- Python 3.12+
- Dependencies: `pandas`, `faker`

The project is managed with `uv`. A virtual environment is included in `.venv/`.

---

## Running the pipeline

### Run everything at once

```bash
uv run python main.py
```

or, if you already have the dependencies installed:

```bash
python main.py
```

This executes every step in order and writes all CSVs to `output/`.

### Run individual steps

Useful when you want to inspect the output of a specific stage:

```bash
uv run python generate_initial_mock_data.py
uv run python explore_data.py
uv run python clean_id_name_dob.py
uv run python clean_phone.py
uv run python clean_medicare.py
uv run python clean_categoricals.py
uv run python clean_email.py
uv run python finalize_and_report.py
```

Each step reads from `output/` and writes the next intermediate file back to `output/`.

---

## What each script does

### `main.py`

The end-to-end runner. It creates the `output/` directory if it doesn't exist, then runs every step in the correct order using `subprocess`. If any step fails, the pipeline stops and reports the failure.

**Use it when:** you want to regenerate the entire dataset and both final deliverables with one command.

---

### `generate_initial_mock_data.py`

**Step 1 — Create the messy input.**

Generates `output/mock_legacy_export.csv`, a realistic legacy PMS client export with 180 base rows plus deliberately injected messiness:

- Mixed date formats (`DD/MM/YYYY`, `MM-DD-YYYY`, `Month DD, YYYY`, `YYYY-MM-DD`, blank).
- Mixed phone formats (no country code, spaces, bracketed area codes, already `+61`, missing).
- Medicare numbers with dashes, spaces, or clean digits; some with simulated transcription errors.
- Categorical values written many ways (`Yes`/`Y`/`TRUE`/`1`, state names and abbreviations, etc.).
- Placeholder text (`N/A`, `Unknown`, `-`) in the Notes field.
- Multi-value email cells (`personal@example.com, work@workmail.com`).
- Duplicate-ish rows: the same person entered twice with small variations.
- Rows with missing `PatientID` entirely.

The random seed is fixed (`random.seed(42)`), so rerunning produces the same data.

**Output:** `output/mock_legacy_export.csv`

---

### `explore_data.py`

**Step 2 — Profile the data before cleaning.**

Reads `output/mock_legacy_export.csv` and quantifies every major data-quality problem:

- Missing required `PatientID`s.
- Duplicate `PatientID`s.
- Likely duplicate clients (same normalised name + raw DOB).
- Phone format breakdown.
- Email problems (blank, multiple in one cell, malformed).
- Date-of-birth format breakdown.
- Medicare format breakdown.
- Raw distinct values for State, PrivacyConsent, and IsArchived.
- Placeholder text in Notes.

This step produces no output file; it just prints a report so you can see the scale of each issue before deciding how to clean it.

**Input:** `output/mock_legacy_export.csv`

---

### `clean_id_name_dob.py`

**Step 3 — Clean IDs, names, and dates of birth.**

Reads `output/mock_legacy_export.csv` and produces `output/step3_partial_clean.csv`.

It does three things:

1. **Missing PatientID handling.** For every row with a blank `PatientID`, it searches rows that do have IDs and reports possible matches with confidence levels:
   - `HIGH` — name + DOB + (phone or email) match.
   - `MEDIUM` — name + DOB match.
   - `LOW` — name only.
   No IDs are invented; every case is flagged for manual review.

2. **Name normalisation.** Strips surrounding whitespace and applies `.title()` so `ANITA` and `anita` both become `Anita`.

3. **DOB parsing.** Tries known formats (`YYYY-MM-DD`, `DD/MM/YYYY`, `Month DD, YYYY`). For the ambiguous `MM-DD-YYYY` / `DD-MM-YYYY` pattern, it only resolves when one number is greater than 12; otherwise it flags the row as `ambiguous` rather than guessing.

Adds helper columns: `_original_row`, `FirstName_clean`, `LastName_clean`, `DOB_parsed`, `DOB_status`, `DOB_note`.

**Input:** `output/mock_legacy_export.csv`  
**Output:** `output/step3_partial_clean.csv`

---

### `clean_phone.py`

**Step 4 — Normalise Australian phone numbers to `+61...`.**

Reads `output/step3_partial_clean.csv` and produces `output/step4_partial_clean.csv`.

Australian mobiles and landlines are both 10 digits starting with `0`; the second digit distinguishes them. The script handles:

- Already-correct `+61` numbers (validates the national part).
- Standard domestic numbers starting with `0` (classifies as mobile `04` or landline `02/03/07/08`, drops the leading `0`, adds `+61`).
- Bracketed area codes like `(7) 3153 2476` (recovers the dropped leading `0` only for valid landline area codes).
- Blanks.
- Everything else is flagged `unrecognised` instead of being guessed.

Adds helper columns: `Phone_clean`, `Phone_status`, `Phone_note`.

**Input:** `output/step3_partial_clean.csv`  
**Output:** `output/step4_partial_clean.csv`

---

### `clean_medicare.py`

**Step 5 — Normalise and validate Medicare numbers.**

Reads `output/step4_partial_clean.csv` and produces `output/step5_partial_clean.csv`.

Steps:

1. Strip all non-digits.
2. Check length (must be exactly 10 digits).
3. Run the standard Australian Medicare checksum: apply weights `[1, 3, 7, 9, 1, 3, 7, 9]` to the first 8 digits, take `mod 10`, and compare to the 9th digit.

Rows are classified as:

- `blank` — empty.
- `normalised` — 10 digits and passes checksum.
- `checksum_failed` — 10 digits but structurally impossible (likely transcription error).
- `wrong_length` — not 10 digits.

Adds helper columns: `Medicare_clean`, `Medicare_status`, `Medicare_note`.

**Input:** `output/step4_partial_clean.csv`  
**Output:** `output/step5_partial_clean.csv`

---

### `clean_categoricals.py`

**Step 6 — Normalise State, PrivacyConsent, and IsArchived.**

Reads `output/step5_partial_clean.csv` and produces `output/step6_partial_clean.csv`.

These are lookup-table problems, not computation problems. The script builds case-insensitive lookups and maps messy raw values to canonical splose values:

- **State** → `SA`, `VIC`, `NSW`, `QLD`.
- **PrivacyConsent** → `Accepted`, `Rejected`, or `No response`. Blanks are explicitly treated as `No response` because splose treats "unknown consent" as its own value.
- **IsArchived** → `YES` or blank. Anything meaning "not archived" (including blank) becomes a true blank.

Unknown values are flagged `unrecognised` rather than silently dropped.

Adds helper columns: `State_clean`, `State_status`, `PrivacyConsent_clean`, `PrivacyConsent_status`, `IsArchived_clean`, `IsArchived_status`.

**Input:** `output/step5_partial_clean.csv`  
**Output:** `output/step6_partial_clean.csv`

---

### `clean_email.py`

**Step 7 — Handle multi-value email cells.**

Reads `output/step6_partial_clean.csv` and produces `output/step7_partial_clean.csv`.

This is a policy decision, not a pure cleaning one. splose allows only one email per cell. The script:

- Splits cells on commas.
- Uses the first listed email as the primary value.
- Logs every additional email in a report so nothing is silently discarded.
- Reports the frequency of multi-email rows as a product observation.

Classifies rows as `blank`, `single`, or `multiple_resolved`.

Adds helper columns: `Email_clean`, `Email_status`.

**Input:** `output/step6_partial_clean.csv`  
**Output:** `output/step7_partial_clean.csv`

---

### `finalize_and_report.py`

**Step 8 — Final integration, deduplication, and deliverables.**

Reads `output/step7_partial_clean.csv` and produces the two final files.

It does four things:

1. **Trivial leftover fields.**
   - `Postcode_clean` copies `Postcode` (kept as string throughout to protect leading zeros).
   - `Notes_clean` strips placeholder text (`N/A`, `Unknown`, `-`, `TBC`) back to true blanks.

2. **Real deduplication on cleaned fields.** Groups by normalised name, then compares pairs on parsed DOB, cleaned phone, and cleaned email. Produces `HIGH`/`MEDIUM`/`LOW` confidence pairs; name-only matches across the whole dataset are ignored as too noisy.

3. **Consolidated flagging.** Gathers every bad signal from every field plus duplicate flags into a single `_flags` list per row.

4. **Writes deliverables.**
   - `output/clean_import_ready.csv` — rows with zero flags, mapped to splose's Client import schema.
   - `output/migration_review_report.csv` — flagged rows, sorted by issue count, with human-readable evidence.

**Input:** `output/step7_partial_clean.csv`  
**Outputs:** `output/clean_import_ready.csv`, `output/migration_review_report.csv`

---

## Output files

All files are written to the `output/` directory:

- `mock_legacy_export.csv` — the raw, messy input.
- `step3_partial_clean.csv` through `step7_partial_clean.csv` — intermediate snapshots after each cleaning stage.
- `clean_import_ready.csv` — final import file for splose, containing only rows with no flags.
- `migration_review_report.csv` — every row that needs manual review, with the specific issues found.

---

## Design principles

- **Evidence over silent fixes.** Every script reports what it found before changing it.
- **No invented IDs.** Missing PatientIDs are flagged with possible matches, not silently filled in.
- **No guessing on ambiguity.** Ambiguous DOBs and unrecognisable phone numbers are flagged for review.
- **Clean before dedup.** Deduplication runs on normalised names, parsed dates, and cleaned contact details so real duplicates are not missed.
- **Reproducible.** `generate_initial_mock_data.py` uses a fixed random seed, so rerunning the pipeline produces the same starting data.
