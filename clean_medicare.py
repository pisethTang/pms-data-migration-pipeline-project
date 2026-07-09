"""
STEP 5: Normalise and VALIDATE Medicare numbers.

This field is different from phone/DOB in one important way: it's not just
about reformatting inconsistent input, it's about catching numbers that are
STRUCTURALLY IMPOSSIBLE, not just oddly formatted.

splose's rule: digits only, exactly 10 characters (NNNNNNNNNN).

But "10 digits" isn't the same as "a valid Medicare number." Australian
Medicare numbers use a published check-digit algorithm: the first 8 digits
are run through a weighted checksum, and the 9th digit must match the
result. If it doesn't, the number is impossible - not just unusually
formatted - which usually means a transcription error somewhere (a
mistyped digit, two digits swapped).

CAVEAT (being honest about this, not overclaiming): this is the standard
publicly documented AU Medicare check-digit algorithm (weights applied to
digits 1-8, mod 10, compared to digit 9). I'm confident in it from general
technical knowledge, but if you want to state this confidently in an
interview, double-check it against an authoritative source first - don't
repeat a claim you haven't personally verified.
"""

import re
import pandas as pd

df = pd.read_csv("output/step4_partial_clean.csv", dtype=str, keep_default_na=False)

CHECKSUM_WEIGHTS = [1, 3, 7, 9, 1, 3, 7, 9]


def medicare_checksum_valid(ten_digits):
    """Returns True if digit 9 matches the weighted checksum of digits 1-8."""
    base_digits = [int(d) for d in ten_digits[:8]]
    check_digit = int(ten_digits[8])
    total = sum(d * w for d, w in zip(base_digits, CHECKSUM_WEIGHTS))
    return (total % 10) == check_digit


def normalise_medicare(raw):
    """
    Returns (cleaned_value, status, note)
      status: 'blank' | 'normalised' | 'checksum_failed' | 'wrong_length'
    """
    raw = raw.strip()
    if raw == "":
        return "", "blank", None

    digits = re.sub(r"[^\d]", "", raw)

    if len(digits) != 10:
        return raw, "wrong_length", f"expected 10 digits, got {len(digits)}"

    if medicare_checksum_valid(digits):
        return digits, "normalised", "passed checksum validation"
    else:
        # This is the important case: it LOOKS fine (right length, all
        # digits) but is structurally impossible. This is a stronger
        # signal of a real data entry error than formatting alone could
        # ever catch.
        return digits, "checksum_failed", "10 digits but fails Medicare checksum - likely a transcription error"


results = df["Medicare"].apply(normalise_medicare)
df["Medicare_clean"] = results.apply(lambda r: r[0])
df["Medicare_status"] = results.apply(lambda r: r[1])
df["Medicare_note"] = results.apply(lambda r: r[2])

print("=" * 70)
print("MEDICARE NORMALISATION — status breakdown")
print("=" * 70)
print(df["Medicare_status"].value_counts().to_string())

print("\nSample of successful conversions:")
sample = df[df["Medicare_status"] == "normalised"][["Medicare", "Medicare_clean"]].head(5)
for _, row in sample.iterrows():
    print(f"  '{row['Medicare']}'  ->  '{row['Medicare_clean']}'")

checksum_failed = df[df["Medicare_status"] == "checksum_failed"]
print(f"\nFlagged: right length, but FAILS checksum ({len(checksum_failed)} rows):")
print("(These look superficially fine - this is exactly why structural")
print(" validation matters more than just format-checking.)")
for _, row in checksum_failed.head(8).iterrows():
    pid = row["PatientID"] or "(missing)"
    print(f"  PatientID {pid}: '{row['Medicare']}' -> cleaned to '{row['Medicare_clean']}' (checksum fails)")

wrong_length = df[df["Medicare_status"] == "wrong_length"]
print(f"\nFlagged: wrong digit count ({len(wrong_length)} rows)")

df.to_csv("output/step5_partial_clean.csv", index=False)
print("\nSaved progress -> output/step5_partial_clean.csv")