"""
STEP 7: Handle multi-value email cells.

This field is a genuinely different KIND of problem from everything else
in this pipeline. Phone, DOB, and Medicare all had exactly one correct
value hiding behind messy formatting - the job was to RECOVER it. A cell
like "john.smith@example.com, john@workmail.com" has no hidden correct
answer - both emails are real and valid. This is a POLICY decision, not
a cleaning decision.

The default chosen here (documented, not hidden):
  - Take the FIRST listed email as the primary value for splose's single
    Email column. This is an arbitrary tie-break, not a smart heuristic -
    being honest about that matters, because it's an interview-defensible
    answer ("I picked first-listed as a simple, consistent default") vs.
    an indefensible one ("I have a clever algorithm for this" when it's
    really just index [0]).
  - The dropped email is NEVER silently discarded. It goes into the same
    evidence-based report pattern used for missing IDs and duplicates
    earlier in this pipeline - same shape, reused on purpose, because the
    underlying principle (flag ambiguity with evidence, let a human
    decide) doesn't change just because the field changed.
  - We do NOT redesign splose's schema to accept multiple emails - their
    own published import rules explicitly forbid multi-value cells. That
    decision belongs to splose's product/engineering team, not to this
    pipeline. If this pattern is frequent enough to matter (and at ~11%
    of rows here, it is), the right move is to FLAG it as a product
    observation, not silently work around it.
"""

import pandas as pd

df = pd.read_csv("output/step6_partial_clean.csv", dtype=str, keep_default_na=False)


def split_emails(raw):
    """Returns a list of individual emails found in the cell, trimmed."""
    if raw.strip() == "":
        return []
    return [e.strip() for e in raw.split(",") if e.strip() != ""]


multi_email_report = []

def resolve_email(raw, patient_id):
    emails = split_emails(raw)

    if len(emails) == 0:
        return "", "blank"

    if len(emails) == 1:
        return emails[0], "single"

    # Multiple emails found - apply the documented default, then log evidence.
    primary = emails[0]
    secondary = emails[1:]
    multi_email_report.append({
        "patient_id": patient_id or "(missing)",
        "all_emails_found": emails,
        "chosen_primary": primary,
        "not_used": secondary,
        "recommended_action": (
            "Multiple emails found on import. First email used as primary "
            "by default - confirm with client which address they prefer, "
            "or check with them directly if this matters for communication."
        ),
    })
    return primary, "multiple_resolved"


results = df.apply(lambda row: resolve_email(row["Email"], row["PatientID"]), axis=1)
df["Email_clean"] = results.apply(lambda r: r[0])
df["Email_status"] = results.apply(lambda r: r[1])

print("=" * 70)
print("EMAIL — status breakdown")
print("=" * 70)
print(df["Email_status"].value_counts().to_string())

print(f"\nMulti-email rows resolved & logged for follow-up ({len(multi_email_report)} rows):")
for entry in multi_email_report[:8]:
    print(f"\n  PatientID: {entry['patient_id']}")
    print(f"    All emails found: {entry['all_emails_found']}")
    print(f"    Chosen as primary: {entry['chosen_primary']}")
    print(f"    NOT used (not lost - just not in the primary field): {entry['not_used']}")

# This is the kind of thing worth surfacing as a product observation, not
# just an individual-row fix - if it's this common, it's a pattern, not
# an exception.
pct = len(multi_email_report) / len(df) * 100
print(f"\nFrequency: {len(multi_email_report)}/{len(df)} rows ({pct:.1f}%) had multiple emails.")
print("At this frequency, this is worth flagging to Product as a recurring")
print("pattern across customer migrations, not just handling case-by-case.")

df.to_csv("output/step7_partial_clean.csv", index=False)
print("\nSaved progress -> output/step7_partial_clean.csv")