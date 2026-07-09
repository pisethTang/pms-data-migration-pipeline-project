# PMS Data Migration Pipeline

A reproducible, evidence-based data-cleaning pipeline that takes a messy legacy Practice Management System (PMS) client export and prepares it for import into splose.

The pipeline is deliberately broken into small, sequential scripts. Each script focuses on one field or one class of problem, prints the evidence it found, and writes its output to the `output/` folder so the next step can pick it up.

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

## Requirements

- Python 3.12+
- Dependencies: `pandas`, `faker`

The project is managed with `uv`. A virtual environment is included in `.venv/`.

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

## Pipeline steps

| Step | Script | What it handles |
|------|--------|-----------------|
| 1 | `generate_initial_mock_data.py` | Creates `output/mock_legacy_export.csv` with realistic messiness: mixed dates, phone formats, Medicare formatting, duplicate-ish rows, missing IDs, etc. |
| 2 | `explore_data.py` | Quantifies missing IDs, duplicates, phone/DOB/Medicare format spread, categorical chaos, and placeholder text. |
| 3 | `clean_id_name_dob.py` | Flags missing PatientIDs with match evidence, normalises names, parses DOBs, leaves ambiguous dates unresolved. |
| 4 | `clean_phone.py` | Classifies Australian mobiles vs landlines and normalises to `+61...`; flags unrecognised numbers instead of guessing. |
| 5 | `clean_medicare.py` | Strips formatting and validates the Medicare checksum; flags transcription errors. |
| 6 | `clean_categoricals.py` | Maps state, privacy consent, and archived-flag variants to canonical values; flags unknown values. |
| 7 | `clean_email.py` | Splits multi-value email cells, keeps the first as primary, and logs the rest for review. |
| 8 | `finalize_and_report.py` | Re-runs deduplication on cleaned fields, maps clean rows to splose's schema, and writes the review report. |

## Output files

All files are written to the `output/` directory:

- `mock_legacy_export.csv` — the raw, messy input.
- `step3_partial_clean.csv` through `step7_partial_clean.csv` — intermediate snapshots after each cleaning stage.
- `clean_import_ready.csv` — final import file for splose, containing only rows with no flags.
- `migration_review_report.csv` — every row that needs manual review, with the specific issues found.

## Design principles

- **Evidence over silent fixes.** Every script reports what it found before changing it.
- **No invented IDs.** Missing PatientIDs are flagged with possible matches, not silently filled in.
- **No guessing on ambiguity.** Ambiguous DOBs and unrecognisable phone numbers are flagged for review.
- **Clean before dedup.** Deduplication runs on normalised names, parsed dates, and cleaned contact details so real duplicates are not missed.
- **Reproducible.** `generate_initial_mock_data.py` uses a fixed random seed, so rerunning the pipeline produces the same starting data.
