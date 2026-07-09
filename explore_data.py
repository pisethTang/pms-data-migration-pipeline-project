"""
STEP 2: Profile the messy data - quantify what we're dealing with BEFORE
writing any cleaning logic.

Why this step exists: eyeballing a spreadsheet catches obvious formatting
issues (casing, date formats) because those are visible in every row you
look at. It does NOT reliably catch:
  - missing required fields (you'd have to check every single row)
  - duplicates (you'd have to compare rows against each other)
  - multi-value cells (easy to skim past)

A profiling pass turns "I think there might be some duplicates" into
"there are exactly 6 likely duplicate clients, here they are." That's the
difference between a guess and something you can act on - and it's also
what you'd actually show a customer or hand to Engineering as evidence,
rather than just saying "the data's messy."
"""

import re
import pandas as pd

df = pd.read_csv("output/mock_legacy_export.csv", dtype=str, keep_default_na=False)

print(f"df = {df}")
print(f"Total rows: {len(df)}\n")

# --- 1. Required field check ------------------------------------------------
# splose's rule: PatientID is required. This is the single most important
# check, because it's the one that determines whether a row can even be
# imported at all, not just whether it looks tidy.
missing_id = df[df["PatientID"].str.strip() == ""]
print(f"[REQUIRED FIELD] Rows missing PatientID: {len(missing_id)}")

duplicate_ids = df[df["PatientID"].str.strip() != ""]
dup_id_counts = duplicate_ids["PatientID"].value_counts()
dup_ids = dup_id_counts[dup_id_counts > 1]
print(f"[REQUIRED FIELD] PatientIDs used more than once: {len(dup_ids)}\n")

# --- 2. Likely duplicate clients (different IDs, same person) --------------
# Simple first pass: normalise name + DOB and group. This is intentionally
# crude (exact match after normalising), not fuzzy matching yet - we want to
# know the SCALE of the duplicate problem before deciding how clever the
# matching logic needs to be. Don't reach for a sophisticated algorithm
# before you know if a simple one already catches most of it.
df["_name_key"] = (
    df["FirstName"].str.strip().str.lower() + "_" + df["LastName"].str.strip().str.lower()
)
likely_dupes = df[df.duplicated(subset=["_name_key", "DOB"], keep=False) & (df["_name_key"] != "_")]
print(f"[DUPLICATES] Rows that are part of a likely-duplicate group: {len(likely_dupes)}")
if len(likely_dupes):
    print(likely_dupes[["PatientID", "FirstName", "LastName", "DOB", "Phone"]].to_string(index=False))
print()

# --- 3. Phone number format spread ------------------------------------------
def phone_pattern(p):
    p = p.strip()
    if p == "":
        return "blank"
    if p.startswith("+61"):
        return "has_country_code"
    if p.startswith("("):
        return "bracketed_area_code"
    if " " in p:
        return "spaced_no_country_code"
    return "digits_only_no_formatting"

phone_patterns = df["Phone"].apply(phone_pattern).value_counts()
print("[PHONE] Format breakdown:")
print(phone_patterns.to_string())
print()

# --- 4. Email problems -------------------------------------------------------
blank_email = (df["Email"].str.strip() == "").sum()
multi_email = df["Email"].str.contains(",").sum()
malformed_email = (
    (df["Email"].str.strip() != "")
    & (~df["Email"].str.contains(",", regex=False))
    & (~df["Email"].str.contains("@", regex=False))
).sum()
print("[EMAIL]")
print(f"  Blank: {blank_email}")
print(f"  Multiple emails in one cell: {multi_email}")
print(f"  Malformed (no @, single value): {malformed_email}\n")

# --- 5. Date of birth format spread ------------------------------------------
def dob_pattern(d):
    d = d.strip()
    if d == "":
        return "blank"
    if re.match(r"^\d{4}-\d{2}-\d{2}$", d):
        return "already_correct_YYYY-MM-DD"
    if re.match(r"^\d{2}/\d{2}/\d{4}$", d):
        return "DD/MM/YYYY_style"
    if re.match(r"^\d{2}-\d{2}-\d{4}$", d):
        return "MM-DD-YYYY_style_ambiguous"
    if re.match(r"^[A-Za-z]+ \d{1,2}, \d{4}$", d):
        return "Month_DD,_YYYY_style"
    return "other_unrecognised"

dob_patterns = df["DOB"].apply(dob_pattern).value_counts()
print("[DATE OF BIRTH] Format breakdown:")
print(dob_patterns.to_string())
print()

# --- 6. Medicare number format spread ---------------------------------------
def medicare_pattern(m):
    m = m.strip()
    if m == "":
        return "blank"
    if "-" in m:
        return "dashed"
    if " " in m:
        return "spaced"
    return "digits_only"

medicare_patterns = df["Medicare"].apply(medicare_pattern).value_counts()
print("[MEDICARE] Format breakdown:")
print(medicare_patterns.to_string())
print()

# --- 7. Categorical field chaos (State, PrivacyConsent, IsArchived) --------
print("[STATE] Raw distinct values found:")
print(df["State"].value_counts().to_string())
print()

print("[PRIVACY CONSENT] Raw distinct values found:")
print(df["PrivacyConsent"].value_counts().to_string())
print()

print("[IS ARCHIVED] Raw distinct values found:")
print(df["IsArchived"].value_counts().to_string())
print()

# --- 8. Placeholder text instead of true blanks ------------------------------
placeholder_pattern = re.compile(r"^(n/?a|unknown|-+|tbc)$", re.IGNORECASE)
placeholder_notes = df["Notes"].apply(lambda x: bool(placeholder_pattern.match(x.strip())))
print(f"[PLACEHOLDER TEXT] Rows where Notes contains a fake-blank like 'n/a': {placeholder_notes.sum()}")

print(f"df = {df}")
print(f"Total rows: {len(df)}\n")