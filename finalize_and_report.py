"""
STEP 8: Final integration.

Three things happen here:

1. Two trivial leftover fields get handled inline (Postcode, Notes) - not
   worth their own scripts, but still worth a comment on WHY each matters:
     - Postcode: as long as it's read/written as a STRING the whole way
       through (which this pipeline has done since step 1), leading zeros
       like "0229" survive intact. The classic, very common bug is loading
       a CSV into pandas/Excel and letting it auto-infer postcode as a
       number, silently turning "0229" into "229". Worth knowing this
       exists even though our pipeline already avoids it.
     - Notes: strip placeholder text ("N/A", "TBC", "-") back to a true
       blank, since splose's own rule explicitly says don't write
       placeholder text, leave unknowns blank.

2. Deduplication gets re-run PROPERLY - on the now-fully-cleaned fields
   (normalised names, parsed DOB, normalised phone/email), across the
   WHOLE dataset, not just the missing-ID rows from step 3. This is the
   direct payoff of the rule we set back in step 3: "you can't trust
   dedup on raw text." Two rows can each have a perfectly valid, distinct
   PatientID and STILL be the same real person entered twice - that's a
   different (and arguably more dangerous) case than a missing ID, because
   nothing about either row looks broken on its own.

3. Everything gets split into two real deliverables:
     - output/clean_import_ready.csv  -> rows with zero flags, mapped into
       splose's actual Client import schema, ready to hand off
     - output/migration_review_report.csv -> every flagged row, with the
       specific evidence for why it was flagged, for the Customer team
       to action without needing to re-investigate from scratch

NOTE on the target schema below: column names are reconstructed from
splose's publicly documented import fields, not copy-pasted from a literal
live template. If using this for anything beyond portfolio/interview
purposes, cross-check the exact current header row against their live
docs first - don't assume this reconstruction is byte-for-byte accurate.
"""

import re
import pandas as pd
from itertools import combinations

df = pd.read_csv("output/step7_partial_clean.csv", dtype=str, keep_default_na=False)

# =============================================================================
# PART A: trivial leftover fields
# =============================================================================

# Postcode: already a string throughout this pipeline (dtype=str on every
# read), so leading zeros are already safe. Nothing to transform - just
# documenting WHY nothing needs to happen here.
df["Postcode_clean"] = df["Postcode"]

PLACEHOLDER_PATTERN = re.compile(r"^(n/?a|unknown|-+|tbc)$", re.IGNORECASE)
df["Notes_clean"] = df["Notes"].apply(lambda x: "" if PLACEHOLDER_PATTERN.match(x.strip()) else x.strip())

# =============================================================================
# PART B: real deduplication, on CLEANED fields, across the whole dataset
# =============================================================================

def emails_match(a, b):
    a, b = a.strip().lower(), b.strip().lower()
    return a != "" and "@" in a and a == b

def phones_match(a, b):
    a, b = re.sub(r"[^\d]", "", a), re.sub(r"[^\d]", "", b)
    return a != "" and a == b

duplicate_groups = []
seen_pairs = set()

# Group by cleaned name first (cheap, avoids comparing every row to every
# other row in the whole dataset - fine at this size either way, but this
# is the habit that matters once a real customer's file has 5,000+ rows).
for (first, last), group in df.groupby(["FirstName_clean", "LastName_clean"]):
    if len(group) < 2:
        continue
    for (i, row_a), (j, row_b) in combinations(group.iterrows(), 2):
        pair_key = tuple(sorted([row_a["_original_row"], row_b["_original_row"]]))
        if pair_key in seen_pairs:
            continue
        seen_pairs.add(pair_key)

        dob_match = row_a["DOB_parsed"] == row_b["DOB_parsed"] and row_a["DOB_parsed"] != ""
        phone_match = phones_match(row_a["Phone_clean"], row_b["Phone_clean"])
        email_match = emails_match(row_a["Email_clean"], row_b["Email_clean"])

        if dob_match and (phone_match or email_match):
            confidence = "HIGH"
        elif dob_match:
            confidence = "MEDIUM"
        else:
            confidence = "LOW"
            continue  # name-only match across the WHOLE dataset is too weak to act on - too many false positives at this confidence

        matched_on = ["FirstName", "LastName"] + \
            (["DOB"] if dob_match else []) + \
            (["Phone"] if phone_match else []) + \
            (["Email"] if email_match else [])

        duplicate_groups.append({
            "row_idx_a": row_a["_original_row"],
            "row_idx_b": row_b["_original_row"],
            "patient_id_a": row_a["PatientID"] or "(missing)",
            "patient_id_b": row_b["PatientID"] or "(missing)",
            "name": f"{first} {last}",
            "confidence": confidence,
            "matched_on": matched_on,
        })

print("=" * 70)
print(f"DEDUPLICATION on cleaned data — {len(duplicate_groups)} likely duplicate pairs found")
print("=" * 70)
for d in duplicate_groups[:8]:
    print(f"  {d['name']}: {d['patient_id_a']} <-> {d['patient_id_b']}  "
          f"(confidence: {d['confidence']}, matched on: {', '.join(d['matched_on'])})")

# =============================================================================
# PART C: consolidated flagging - pull every "needs review" signal from
# every field into ONE row-level view
# =============================================================================

REVIEW_STATUSES = {
    "DOB_status": {"ambiguous", "unrecognised"},
    "Phone_status": {"unrecognised"},
    "Medicare_status": {"checksum_failed", "wrong_length"},
    "State_status": {"unrecognised"},
    "PrivacyConsent_status": {"unrecognised"},
    "IsArchived_status": {"unrecognised"},
    "Email_status": {"multiple_resolved"},
}

def row_flags(row):
    flags = []
    if row["PatientID"].strip() == "":
        flags.append("Missing PatientID")
    for col, bad_statuses in REVIEW_STATUSES.items():
        if row[col] in bad_statuses:
            field_name = col.replace("_status", "")
            flags.append(f"{field_name}: {row[col]} (raw='{row[field_name]}')")
    return flags

df["_flags"] = df.apply(row_flags, axis=1)
df["_dup_flag"] = ""
for d in duplicate_groups:
    for row_idx, other_label in [
        (d["row_idx_a"], d["patient_id_b"]),
        (d["row_idx_b"], d["patient_id_a"]),
    ]:
        match = df["_original_row"] == row_idx
        if match.any():
            idx = df[match].index[0]
            existing = df.at[idx, "_dup_flag"]
            note = f"Possible duplicate of {other_label} ({d['confidence']})"
            df.at[idx, "_dup_flag"] = (str(existing) + "; " + note) if existing else note

df["_has_flags"] = df["_flags"].apply(len).gt(0) | (df["_dup_flag"] != "")

clean_rows = df[~df["_has_flags"]].copy()
flagged_rows = df[df["_has_flags"]].copy()

print(f"\n{'=' * 70}")
print("SUMMARY")
print("=" * 70)
print(f"Total rows:             {len(df)}")
print(f"Clean, ready to import: {len(clean_rows)}")
print(f"Flagged for review:     {len(flagged_rows)}")

# =============================================================================
# PART D: write the two real deliverables
# =============================================================================

# splose's reconstructed Client import schema (see note at top of file re:
# accuracy). We only populate the fields this pipeline actually handles -
# the rest are left as empty columns so the header row still matches their
# expected structure, per their "don't add/remove/rename columns" rule.
SPLOSE_CLIENT_COLUMNS = [
    "ID", "First Name", "Middle Name", "Last Name", "Preferred Name",
    "Sex", "Gender Identity", "Pronouns", "Date of Birth", "Email",
    "Mobile Phone", "Home Phone", "Work Phone", "Fax",
    "Address Line 1", "Address Line 2", "Suburb", "State", "Postcode", "Country",
    "Medicare Number", "Medicare IRN", "Medicare Expiry",
    "DVA Number", "NDIS Number", "NDIS Fund Management",
    "NDIS Plan Start Date", "NDIS Plan End Date",
    "Privacy Policy Acceptance", "Alert", "Client Tags", "Associated Contact IDs",
]

def map_to_splose_schema(row):
    out = {col: "" for col in SPLOSE_CLIENT_COLUMNS}
    out["ID"] = row["PatientID"]
    out["First Name"] = row["FirstName_clean"]
    out["Last Name"] = row["LastName_clean"]
    out["Date of Birth"] = row["DOB_parsed"]
    out["Email"] = row["Email_clean"]
    out["Mobile Phone"] = row["Phone_clean"]
    out["Address Line 1"] = row["Address"]
    out["Suburb"] = row["Suburb"]
    out["State"] = row["State_clean"]
    out["Postcode"] = row["Postcode_clean"]
    out["Country"] = "Australia"
    out["Medicare Number"] = row["Medicare_clean"]
    out["Privacy Policy Acceptance"] = row["PrivacyConsent_clean"]
    out["Alert"] = row["Notes_clean"]
    return out

clean_export = pd.DataFrame([map_to_splose_schema(row) for _, row in clean_rows.iterrows()])
clean_export.to_csv("output/clean_import_ready.csv", index=False)
print(f"\nWrote output/clean_import_ready.csv  ({len(clean_export)} rows, splose Client schema)")

review_rows = []
for _, row in flagged_rows.iterrows():
    all_issues = list(row["_flags"])
    if row["_dup_flag"]:
        all_issues.append(row["_dup_flag"])
    review_rows.append({
        "PatientID": row["PatientID"] or "(missing)",
        "Name": f"{row['FirstName_clean']} {row['LastName_clean']}",
        "Issues Found": " | ".join(all_issues),
        "Issue Count": len(all_issues),
    })

review_export = pd.DataFrame(review_rows).sort_values("Issue Count", ascending=False)
review_export.to_csv("output/migration_review_report.csv", index=False)
print(f"Wrote output/migration_review_report.csv  ({len(review_export)} rows, full evidence per row)")

print("\nSample of the review report (highest-issue rows first):")
print(review_export.head(5).to_string(index=False))