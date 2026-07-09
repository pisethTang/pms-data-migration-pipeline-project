"""
STEP 6: Normalise State, PrivacyConsent, and IsArchived.

Why these three are grouped together: unlike phone numbers or Medicare
numbers, there's no real computation needed here - every messy value maps
to exactly ONE correct value from a small, fixed set. That's a lookup
table problem, not an algorithm problem. Writing three separate near-
identical functions would just be repeating the same pattern three times.

The one thing worth being careful about: an UNRECOGNISED value (something
not in our lookup table at all) should be flagged, not silently dropped
or guessed at. Same principle as every other field in this pipeline -
if we don't have a confident answer, we say so instead of picking one.
"""

import pandas as pd

df = pd.read_csv("output/step5_partial_clean.csv", dtype=str, keep_default_na=False)


def build_lookup(*groups):
    """Takes groups of (correct_value, [list of raw variants]) and builds
    a single case-insensitive lookup dict: raw_variant.lower() -> correct_value."""
    lookup = {}
    for correct, variants in groups:
        for v in variants:
            lookup[v.lower()] = correct
    return lookup


# --- State -------------------------------------------------------------
STATE_LOOKUP = build_lookup(
    ("SA",  ["SA", "South Australia", "S.A.", "S.A"]),
    ("VIC", ["VIC", "Victoria", "Vic."]),
    ("NSW", ["NSW", "New South Wales", "N.S.W", "N.S.W."]),
    ("QLD", ["QLD", "Queensland"]),
)

def normalise_state(raw):
    key = raw.strip().lower()
    if key in STATE_LOOKUP:
        return STATE_LOOKUP[key], "normalised"
    if key == "":
        return "", "blank"
    return raw, "unrecognised"


# --- PrivacyConsent ------------------------------------------------------
# splose requires the EXACT strings: 'Accepted', 'Rejected', or 'No response'
PRIVACY_LOOKUP = build_lookup(
    ("Accepted",    ["Y", "Yes", "TRUE", "1"]),
    ("Rejected",    ["N", "No", "FALSE", "0"]),
)

def normalise_privacy(raw):
    key = raw.strip().lower()
    if key in PRIVACY_LOOKUP:
        return PRIVACY_LOOKUP[key], "normalised"
    if key == "":
        # IMPORTANT: blank here doesn't mean "unknown, leave blank" the way
        # it does for phone or email. splose's schema treats "we don't know
        # if they consented" as its own explicit value, not an empty cell.
        return "No response", "normalised (blank treated as No response)"
    return raw, "unrecognised"


# --- IsArchived ------------------------------------------------------------
# splose wants 'YES' or blank (not a true/false style field at all)
ARCHIVED_LOOKUP = build_lookup(
    ("YES", ["Y", "Yes", "TRUE", "1"]),
)

def normalise_archived(raw):
    key = raw.strip().lower()
    if key in ARCHIVED_LOOKUP:
        return ARCHIVED_LOOKUP[key], "normalised"
    if key in ("n", "no", "false", "0", ""):
        # Anything explicitly "not archived" - or blank - becomes a true
        # blank, since splose only wants the field populated when YES.
        return "", "normalised (not archived)"
    return raw, "unrecognised"


for col, fn in [
    ("State", normalise_state),
    ("PrivacyConsent", normalise_privacy),
    ("IsArchived", normalise_archived),
]:
    results = df[col].apply(fn)
    df[f"{col}_clean"] = results.apply(lambda r: r[0])
    df[f"{col}_status"] = results.apply(lambda r: r[1])

    print("=" * 70)
    print(f"{col.upper()} — status breakdown")
    print("=" * 70)
    print(df[f"{col}_status"].value_counts().to_string())

    unrecognised = df[df[f"{col}_status"] == "unrecognised"]
    if len(unrecognised):
        print(f"\nFlagged — values not in our lookup table ({len(unrecognised)} rows):")
        print(unrecognised[col].value_counts().to_string())
    print()

df.to_csv("output/step6_partial_clean.csv", index=False)
print("Saved progress -> output/step6_partial_clean.csv")