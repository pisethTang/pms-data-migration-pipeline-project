"""
STEP 3: Clean in dependency order.

Order, and WHY this order (worked out by hand before writing any code):
  1. Flag missing PatientIDs first, with evidence - because every later
     step needs something stable to refer to, and because we proved
     earlier that "inventing" an ID (e.g. from row position) risks
     silently creating a duplicate client instead of fixing anything.
  2. Normalise names and parse DOB into real date objects - because we
     also proved that duplicate detection on RAW text silently misses
     matches (e.g. "1957-09-14" vs "14/09/1957" are the same date but
     don't match as strings). Dedup can only be trusted once the fields
     it compares are actually normalised.

Everything in this file produces EVIDENCE for a human, not silent
decisions. No row gets deleted. No ID gets invented. That was the
explicit lesson from working through the missing-ID problem by hand.
"""

import re
import pandas as pd
from datetime import datetime

df = pd.read_csv("output/mock_legacy_export.csv", dtype=str, keep_default_na=False)
df["_original_row"] = df.index  # internal-only reference, never shown to a human as "the" ID

# =============================================================================
# PART A: Missing PatientID handling
# =============================================================================

def find_match_evidence(target_row, candidates):
    """
    For a row with a missing PatientID, look for existing rows (that DO have
    a PatientID) which plausibly describe the same person, and return
    structured evidence - not a silent decision.

    Confidence levels (decided by hand, not arbitrary):
      HIGH   - name + DOB + (phone OR email) all match
      MEDIUM - name + DOB match, but phone/email differ or are blank
      LOW    - name matches only
    """
    target_first = target_row["FirstName"].strip().lower()
    target_last = target_row["LastName"].strip().lower()
    target_dob = target_row["DOB"].strip()
    target_phone = re.sub(r"[^\d]", "", target_row["Phone"])  # digits only, for loose comparison
    target_email = target_row["Email"].strip().lower()

    matches = []
    for _, cand in candidates.iterrows():
        cand_first = cand["FirstName"].strip().lower()
        cand_last = cand["LastName"].strip().lower()
        if cand_first != target_first or cand_last != target_last:
            continue  # name must match at minimum to even be considered

        cand_dob = cand["DOB"].strip()
        cand_phone = re.sub(r"[^\d]", "", cand["Phone"])
        cand_email = cand["Email"].strip().lower()

        name_match = True
        dob_match = (target_dob != "" and target_dob == cand_dob)
        phone_match = (target_phone != "" and target_phone == cand_phone)
        email_match = (target_email != "" and "@" in target_email and target_email == cand_email)

        if name_match and dob_match and (phone_match or email_match):
            confidence = "HIGH"
        elif name_match and dob_match:
            confidence = "MEDIUM"
        elif name_match:
            confidence = "LOW"
        else:
            continue

        matched_fields = ["FirstName", "LastName"]
        if dob_match:
            matched_fields.append("DOB")
        if phone_match:
            matched_fields.append("Phone")
        if email_match:
            matched_fields.append("Email")

        matches.append({
            "candidate_patient_id": cand["PatientID"],
            "confidence": confidence,
            "matched_fields": matched_fields,
        })

    # Highest confidence first
    order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    matches.sort(key=lambda m: order[m["confidence"]])
    return matches


missing_id_rows = df[df["PatientID"].str.strip() == ""]
rows_with_id = df[df["PatientID"].str.strip() != ""]

missing_id_report = []
for _, row in missing_id_rows.iterrows():
    evidence = find_match_evidence(row, rows_with_id)
    missing_id_report.append({
        "internal_ref": f"row_{row['_original_row']}",
        "name": f"{row['FirstName'].strip()} {row['LastName'].strip()}",
        "possible_matches": evidence,
        "recommended_action": (
            "Manual review — likely re-entry of existing client, confirm before merging"
            if evidence and evidence[0]["confidence"] == "HIGH"
            else "Manual review — no confident match found, may be a genuinely new client missing an ID"
            if not evidence
            else "Manual review — possible match found, confirm before deciding"
        ),
    })

print("=" * 70)
print(f"MISSING PATIENT ID REPORT  ({len(missing_id_report)} rows flagged)")
print("=" * 70)
for entry in missing_id_report:
    print(f"\nRow: {entry['internal_ref']}  |  Name: {entry['name']}")
    if entry["possible_matches"]:
        for m in entry["possible_matches"]:
            print(
                f"  -> Possible match: PatientID {m['candidate_patient_id']} "
                f"(confidence: {m['confidence']}, matched on: {', '.join(m['matched_fields'])})"
            )
    else:
        print("  -> No existing PatientID match found.")
    print(f"  Recommended action: {entry['recommended_action']}")

# =============================================================================
# PART B: Name normalisation
# =============================================================================
# Rule: First letter capitalised, rest lower-case, surrounding whitespace
# stripped. This has to happen BEFORE dedup matching, since "RONNIE" and
# "Ronnie" are the same name but won't match as raw strings.

def normalise_name(name):
    return name.strip().title()

df["FirstName_clean"] = df["FirstName"].apply(normalise_name)
df["LastName_clean"] = df["LastName"].apply(normalise_name)

print("\n" + "=" * 70)
print("NAME NORMALISATION — sample of changes")
print("=" * 70)
changed_names = df[
    (df["FirstName"].str.strip() != df["FirstName_clean"])
    | (df["LastName"].str.strip() != df["LastName_clean"])
].head(8)
for _, row in changed_names.iterrows():
    print(f"  '{row['FirstName']}' '{row['LastName']}'  ->  '{row['FirstName_clean']}' '{row['LastName_clean']}'")

# =============================================================================
# PART C: DOB parsing — into an actual date object, not just a re-formatted string
# =============================================================================
# Important: we try formats in a DELIBERATE order. "DD-MM-YYYY vs MM-DD-YYYY"
# is genuinely ambiguous for many values (e.g. 03-04-2020 could be 3 April or
# 4 March) - we can only safely resolve it when one of the two interpretations
# is impossible (day > 12). Anything still ambiguous gets flagged, not guessed.

KNOWN_FORMATS = [
    ("%Y-%m-%d", "already_correct"),
    ("%d/%m/%Y", "DD/MM/YYYY"),
    ("%B %d, %Y", "Month_DD,_YYYY"),
]

def parse_dob(raw):
    raw = raw.strip()
    if raw == "":
        return None, "blank", None  # (parsed_date, status, note)

    for fmt, label in KNOWN_FORMATS:
        try:
            d = datetime.strptime(raw, fmt)
            return d.date(), "parsed", label
        except ValueError:
            continue

    # Try the ambiguous MM-DD-YYYY / DD-MM-YYYY pattern specifically
    m = re.match(r"^(\d{2})-(\d{2})-(\d{4})$", raw)
    if m:
        a, b, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
        a_is_valid_month = 1 <= a <= 12
        b_is_valid_month = 1 <= b <= 12
        if a > 12 and b_is_valid_month:
            # first number can't be a month -> must be DD-MM-YYYY
            return datetime(year, b, a).date(), "parsed", "DD-MM-YYYY_resolved (first number >12)"
        if b > 12 and a_is_valid_month:
            # second number can't be a month -> must be MM-DD-YYYY
            return datetime(year, a, b).date(), "parsed", "MM-DD-YYYY_resolved (second number >12)"
        # both could plausibly be a month - genuinely ambiguous, do not guess
        return None, "ambiguous", f"could be {a:02d}-{b:02d}-{year} or {b:02d}-{a:02d}-{year}"

    return None, "unrecognised", raw

dob_results = df["DOB"].apply(parse_dob)
df["DOB_parsed"] = dob_results.apply(lambda r: r[0])
df["DOB_status"] = dob_results.apply(lambda r: r[1])
df["DOB_note"] = dob_results.apply(lambda r: r[2])

print("\n" + "=" * 70)
print("DOB PARSING — status breakdown")
print("=" * 70)
print(df["DOB_status"].value_counts().to_string())

ambiguous = df[df["DOB_status"] == "ambiguous"]
print(f"\nAmbiguous dates that need a human to resolve ({len(ambiguous)} rows):")
for _, row in ambiguous.head(6).iterrows():
    print(f"  PatientID {row['PatientID'] or '(missing)'}: raw='{row['DOB']}' -> {row['DOB_note']}")

df.to_csv("output/step3_partial_clean.csv", index=False)
print("\nSaved progress -> output/step3_partial_clean.csv")