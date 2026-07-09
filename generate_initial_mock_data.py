"""
STEP 1: Generate a realistic messy "legacy PMS export"

The idea: before we can write any cleaning logic, we need something to clean.
A real customer migrating to splose would hand over an export from their old
system (Halaxy, Cliniko, a spreadsheet, whatever), and that export will have
problems they don't even know about.

Every messiness pattern below isn't random - it's deliberately designed to
violate one of splose's real, documented import rules (their "Golden Rules"
for the standard CSV import). That's the point: if we know exactly what the
target system requires, we know exactly what kinds of input problems will
actually break it.

Run this first. Then open the output CSV and actually look at it before
moving to step 2 - don't just trust this docstring, see the mess yourself.
"""

import csv
import random
from datetime import datetime, timedelta
from faker import Faker

fake = Faker("en_AU")
random.seed(42)  # reproducible mess, so we can compare runs later

NUM_CLIENTS = 180

# --- Messiness generators -------------------------------------------------
# Each function below intentionally produces ONE realistic real-world problem.
# Comment next to each explains which splose rule it will violate.

def messy_phone():
    """Real legacy systems store phone numbers however the receptionist typed
    them. splose requires international format (+614xxxxxxxx). None of these
    formats satisfy that requirement."""
    formats = [
        lambda: f"04{random.randint(10000000, 99999999)}",          # no spacing, no +61
        lambda: f"0{random.randint(2,8)} {random.randint(1000,9999)} {random.randint(1000,9999)}",  # landline w/ spaces
        lambda: f"({random.randint(2,8)}) {random.randint(1000,9999)} {random.randint(1000,9999)}", # bracketed area code
        lambda: f"+61 4{random.randint(10,99)} {random.randint(100,999)} {random.randint(100,999)}", # has +61 but has spaces
        lambda: "",  # missing entirely
    ]
    return random.choice(formats)()


def messy_date_of_birth():
    """splose requires YYYY-MM-DD. Legacy systems and spreadsheets almost
    never store dates this way."""
    dob = fake.date_of_birth(minimum_age=1, maximum_age=95)
    formats = [
        lambda d: d.strftime("%d/%m/%Y"),       # 09/03/2001
        lambda d: d.strftime("%m-%d-%Y"),       # 03-09-2001 (US-style, ambiguous!)
        lambda d: d.strftime("%B %d, %Y"),      # March 9, 2001
        lambda d: d.strftime("%Y-%m-%d"),       # already correct, some rows are fine
        lambda d: "",                           # missing
    ]
    return random.choice(formats)(dob)


CHECKSUM_WEIGHTS = [1, 3, 7, 9, 1, 3, 7, 9]

def messy_medicare():
    """splose wants digits only, NNNNNNNNNN. Real exports usually have
    dashes or spaces because that's how it's printed on the physical card.

    IMPORTANT: real Medicare numbers are correctly checksummed by
    construction (digit 9 is mathematically derived from digits 1-8) -
    nobody types a "random" 10-digit number. Only genuine data-entry
    typos should fail the checksum, and that should be a SMALL minority,
    not the default. So we build a real, valid number first, then
    deliberately corrupt ~8% of rows to simulate realistic transcription
    errors, instead of generating fully random digits."""
    if random.random() < 0.15:
        return ""  # plenty of clients don't have one on file

    base_digits = [random.randint(0, 9) for _ in range(8)]
    check_digit = sum(d * w for d, w in zip(base_digits, CHECKSUM_WEIGHTS)) % 10
    reference_digit = random.randint(0, 9)  # 10th digit isn't part of the checksum
    digits = base_digits + [check_digit, reference_digit]

    # ~8% of rows: simulate a genuine real-world typo by corrupting one digit
    if random.random() < 0.08:
        pos = random.randint(0, 8)  # corrupt within the checksummed portion
        digits[pos] = random.choice([d for d in range(10) if d != digits[pos]])

    n = "".join(str(d) for d in digits)
    style = random.choice(["dashed", "spaced", "clean"])
    if style == "dashed":
        return f"{n[:4]}-{n[4:9]}-{n[9:]}"
    if style == "spaced":
        return f"{n[:4]} {n[4:9]} {n[9:]}"
    return n


def messy_privacy_consent():
    """splose requires the EXACT strings 'Accepted', 'Rejected', or
    'No response'. Legacy systems almost always just store a yes/no
    checkbox, exported as plain text."""
    return random.choice(["Y", "N", "Yes", "No", "yes", "TRUE", "FALSE", "", "1", "0"])


def messy_archived_flag():
    """splose wants 'YES' or blank. Old systems export boolean fields in
    all sorts of native formats."""
    return random.choice(["TRUE", "FALSE", "1", "0", "Y", "N", ""])


def maybe_placeholder(value):
    """The #1 rule splose calls out explicitly: 'leave unknown values blank,
    don't write n/a, unknown, or dashes.' Every real export ignores this."""
    if value == "" and random.random() < 0.4:
        return random.choice(["N/A", "n/a", "Unknown", "-", "--", "TBC"])
    return value


def messy_email(first, last):
    """Sometimes fine, sometimes two emails crammed in one cell (splose
    requires exactly one email per cell), sometimes malformed, sometimes
    blank."""
    roll = random.random()
    if roll < 0.65:
        return f"{first.lower()}.{last.lower()}@example.com"
    elif roll < 0.78:
        # two emails in one cell - violates "one email per cell"
        return f"{first.lower()}.{last.lower()}@example.com, {first.lower()}@workmail.com"
    elif roll < 0.88:
        return f"{first.lower()}{last.lower()}example.com"  # missing @, malformed
    else:
        return ""


STATE_VARIANTS = {
    "SA": ["SA", "South Australia", "S.A.", "sa"],
    "VIC": ["VIC", "Victoria", "Vic."],
    "NSW": ["NSW", "New South Wales", "N.S.W"],
    "QLD": ["QLD", "Queensland", "qld"],
}


def messy_state():
    canonical = random.choice(list(STATE_VARIANTS.keys()))
    return random.choice(STATE_VARIANTS[canonical])


# --- Build the rows --------------------------------------------------------

rows = []
used_ids = []

for i in range(NUM_CLIENTS):
    first = fake.first_name()
    last = fake.last_name()
    client_id = f"PT-{1000 + i}"

    row = {
        "PatientID": client_id,
        "FirstName": random.choice([first, first.upper(), f" {first} "]),  # casing/whitespace mess
        "LastName": random.choice([last, last.lower(), last]),
        "DOB": messy_date_of_birth(),
        "Email": messy_email(first, last),
        "Phone": messy_phone(),
        "Medicare": messy_medicare(),
        "Address": fake.street_address(),
        "Suburb": fake.suburb() if hasattr(fake, "suburb") else fake.city(),
        "State": messy_state(),
        "Postcode": fake.postcode(),
        "PrivacyConsent": messy_privacy_consent(),
        "Notes": maybe_placeholder(""),
        "IsArchived": messy_archived_flag(),
    }
    rows.append(row)
    used_ids.append(client_id)

# Inject ~6 duplicate-ish clients: same real person, re-entered slightly
# differently by a receptionist months apart. This is the single most
# realistic "messy data" problem in any practice management system, and
# exactly why fuzzy matching (not exact matching) earns its place later.
for _ in range(6):
    source = random.choice(rows[:50]).copy()
    dup = source.copy()
    dup["PatientID"] = f"PT-{1000 + NUM_CLIENTS + _}"
    # introduce small human-entry variation
    dup["FirstName"] = dup["FirstName"].strip().capitalize()
    dup["Phone"] = messy_phone()  # often re-entered with a different phone
    rows.append(dup)

# Inject 4 rows with a missing PatientID entirely - this WILL break a naive
# import and is exactly the kind of thing you only catch by looking.
for _ in range(4):
    row = random.choice(rows[:50]).copy()
    row["PatientID"] = ""
    rows.append(row)

random.shuffle(rows)

# --- Write it out -----------------------------------------------------------

fieldnames = list(rows[0].keys())
with open("output/mock_legacy_export.csv", "w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)

print(f"Generated {len(rows)} rows -> output/mock_legacy_export.csv")
print("Now actually open this file and look at it before writing any cleaning code.")