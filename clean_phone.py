"""
STEP 4: Normalise phone numbers to splose's required format (+61...).

Why this is harder than it looks: Australian mobiles and landlines are
structurally different, not just "different formatting" -
  - Mobile:   0 4 XX XXX XXX   (starts with 04, 10 digits total)
  - Landline: 0 X XXXX XXXX    (starts with 0 + single-digit area code
              2, 3, 7 or 8, 10 digits total)
Both are 10 digits starting with 0 - the SECOND digit is what tells them
apart, not the length. That distinction has to be made BEFORE we can
correctly strip the leading 0 and add +61, because the conversion is the
same mechanical step for both, but only once we're confident the input
actually is a valid AU number in the first place.

Same principle as the DOB step: if we can't confidently classify a number,
we do NOT guess and silently produce a wrong "+61" number - we flag it.
A wrong phone number is arguably worse than a missing one, because a
missing one is obviously incomplete, but a wrong one LOOKS valid and could
mean a clinic calls the wrong person, or a healthcare appointment reminder
goes nowhere.
"""

import re
import pandas as pd

df = pd.read_csv("output/step3_partial_clean.csv", dtype=str, keep_default_na=False)

AU_MOBILE_PREFIX = "4"
AU_LANDLINE_AREA_CODES = {"2", "3", "7", "8"}


def normalise_phone(raw):
    """
    Returns (cleaned_value, status, note)
      status: 'normalised' | 'blank' | 'already_correct' | 'unrecognised'
    """
    raw = raw.strip()
    if raw == "":
        return "", "blank", None

    # Strip everything except digits and a leading +
    has_plus = raw.startswith("+")
    digits = re.sub(r"[^\d]", "", raw)

    # Case 1: already has country code (61...) - just verify shape and
    # re-format spacing consistently, don't re-derive from scratch.
    if has_plus and digits.startswith("61"):
        national_part = digits[2:]  # strip the 61
        if len(national_part) == 9 and national_part[0] in ({AU_MOBILE_PREFIX} | AU_LANDLINE_AREA_CODES):
            return f"+61{national_part}", "already_correct", None
        return raw, "unrecognised", f"has +61 prefix but national part is malformed: {national_part}"

    # Case 3: bracketed area code WITHOUT the leading 0, e.g. "(7) 3153 2476".
    # This looks like 9 digits (not the expected 10), but it's not actually
    # ambiguous - Australia only has 4 valid geographic area codes
    # (02, 03, 07, 08), and bracket notation is only ever used for landline
    # area codes, never mobiles. So if the bracketed digit is one of those
    # four, there's exactly ONE valid interpretation: the leading 0 was
    # dropped inside the bracket. If it's any other digit (4, 5, 6, 9...),
    # there's no valid AU interpretation at all, and we leave it flagged -
    # same "eliminate the impossible reading" logic used for the DOB field.
    bracket_match = re.match(r"^\((\d)\)\s*(.+)$", raw)
    if bracket_match:
        area_digit, rest_raw = bracket_match.groups()
        rest = re.sub(r"[^\d]", "", rest_raw)  # strip any spaces/dashes within the number itself
        if len(rest) == 8:
            if area_digit in AU_LANDLINE_AREA_CODES:
                return f"+61{area_digit}{rest}", "normalised", f"recovered bracketed area code 0{area_digit} (leading 0 was dropped)"
            return raw, "unrecognised", f"bracketed digit '{area_digit}' is not a valid AU area code"

    # Case 2: standard AU domestic format - starts with a single leading 0,
    # 10 digits total (0 + 9-digit national number).
    if digits.startswith("0") and len(digits) == 10:
        second_digit = digits[1]
        national_part = digits[1:]  # drop the leading 0, keep the 9 digits
        if second_digit == AU_MOBILE_PREFIX:
            return f"+61{national_part}", "normalised", "classified as mobile (04 prefix)"
        if second_digit in AU_LANDLINE_AREA_CODES:
            return f"+61{national_part}", "normalised", f"classified as landline (area code 0{second_digit})"
        # starts with 0 and right length, but second digit isn't a known
        # mobile/landline prefix (e.g. 05, 06, 09 aren't standard AU codes)
        return raw, "unrecognised", f"starts with 0 but unexpected second digit: {second_digit}"

    # Anything else (wrong length, doesn't start with 0 or +61) - don't guess.
    return raw, "unrecognised", f"doesn't match expected AU shape (got {len(digits)} digits)"


results = df["Phone"].apply(normalise_phone)
df["Phone_clean"] = results.apply(lambda r: r[0])
df["Phone_status"] = results.apply(lambda r: r[1])
df["Phone_note"] = results.apply(lambda r: r[2])

print("=" * 70)
print("PHONE NORMALISATION — status breakdown")
print("=" * 70)
print(df["Phone_status"].value_counts().to_string())

print("\nSample of successful conversions:")
sample = df[df["Phone_status"] == "normalised"][["Phone", "Phone_clean", "Phone_note"]].head(6)
for _, row in sample.iterrows():
    print(f"  '{row['Phone']}'  ->  '{row['Phone_clean']}'   ({row['Phone_note']})")

unrecognised = df[df["Phone_status"] == "unrecognised"]
print(f"\nFlagged for manual review ({len(unrecognised)} rows) — these were NOT guessed:")
for _, row in unrecognised.head(8).iterrows():
    pid = row["PatientID"] or "(missing)"
    print(f"  PatientID {pid}: raw='{row['Phone']}' -> {row['Phone_note']}")

df.to_csv("output/step4_partial_clean.csv", index=False)
print("\nSaved progress -> output/step4_partial_clean.csv")