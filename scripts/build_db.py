"""Build the clean LedgerMind Demo Bank database from the raw PKDD'99 files.

Input:  data/raw/*.asc  (downloaded by scripts/download_data.py)

Cleaning rules:
- every date moves forward 28 years (1993 -> 2021); weekdays and leap years stay the same
- Czech codes are translated to English
- birth_number is split into birth_date + gender
- blanks ("" or " ") and "?" become empty (NULL)
- amounts keep their numbers and are shown as rupees (relabelled from CZK, not converted)
"""

import sqlite3
from pathlib import Path

import pandas as pd

from synthetic_merchants import make_card_payments, make_merchants

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "data" / "raw"
DB_PATH = PROJECT_ROOT / "data" / "ledgermind.db"
SCHEMA_PATH = PROJECT_ROOT / "scripts" / "schema.sql"

YEAR_SHIFT = 28  # 28 years keeps weekdays and leap years exactly the same

# ---------- Czech -> English translations ----------
STATEMENT_FREQUENCY = {
    "POPLATEK MESICNE": "monthly",
    "POPLATEK TYDNE": "weekly",
    "POPLATEK PO OBRATU": "after_transaction",
}

ACCOUNT_USER_ROLE = {
    "OWNER": "owner",
    "DISPONENT": "authorised_user",
}

TRANSACTION_DIRECTION = {
    "PRIJEM": "credit",   # money in
    "VYDAJ": "debit",     # money out
    "VYBER": "debit",     # cash withdrawal (an odd third code for money out)
}

TRANSACTION_OPERATION = {
    "VYBER KARTOU": "card_payment",
    "VKLAD": "cash_deposit",
    "VYBER": "cash_withdrawal",
    "PREVOD NA UCET": "transfer_out",
    "PREVOD Z UCTU": "transfer_in",
    "": "interest_credit",  # blank operation = interest added by the bank
}

CATEGORY = {  # the raw column k_symbol: what the money was for
    "POJISTNE": "insurance",
    "SLUZBY": "statement_fee",
    "UROK": "interest",
    "SANKC. UROK": "penalty_interest",
    "SIPO": "household_bill",
    "DUCHOD": "pension",
    "UVER": "loan_repayment",
    "LEASING": "leasing",
    "": None,   # no category given
    " ": None,  # no category given (written as a single space)
}

LOAN_STATUS = {
    "A": "finished_paid",
    "B": "finished_unpaid",
    "C": "running_ok",
    "D": "running_in_debt",
}


# ---------- helper functions ----------
def read_raw(name):
    """Read one raw .asc file. Every value is read as text; we convert numbers ourselves."""
    return pd.read_csv(RAW_DIR / f"{name}.asc", sep=";", dtype=str, keep_default_na=False)


def to_int(column):
    """Text -> whole numbers. Blanks and '?' become empty (NULL)."""
    return pd.to_numeric(column.replace({"": None, "?": None})).astype("Int64")


def to_float(column):
    """Text -> decimal numbers. Blanks and '?' become empty (NULL)."""
    return pd.to_numeric(column.replace({"": None, "?": None})).astype("Float64")


def translate(column, mapping):
    """Swap Czech codes for English ones. Stops with an error if a code has no translation."""
    unknown = set(column) - set(mapping)
    if unknown:
        raise ValueError(f"No translation for: {unknown}")
    return column.map(mapping)


def shift_date(yymmdd):
    """'930101' -> '2021-01-01'. Reads the first 6 characters as YYMMDD (19YY), then adds 28 years."""
    year = 1900 + int(yymmdd[:2]) + YEAR_SHIFT
    return f"{year}-{yymmdd[2:4]}-{yymmdd[4:6]}"


def gender_from(birth_number):
    """'706213' -> 'F'. Women have 50 added to the month."""
    if int(birth_number[2:4]) > 50:
        return "F"
    return "M"


def birth_date_from(birth_number):
    """'706213' -> '1998-12-13'. Removes the +50 for women, then shifts the date like all others."""
    month = int(birth_number[2:4])
    if month > 50:
        month = month - 50
    return shift_date(f"{birth_number[:2]}{month:02d}{birth_number[4:6]}")


# ---------- one cleaning function per table ----------
def clean_districts():
    raw = read_raw("district")
    return pd.DataFrame({
        "district_id": to_int(raw["A1"]),
        "district_name": raw["A2"],
        "region": raw["A3"],
        "population": to_int(raw["A4"]),
        "urban_pct": to_float(raw["A10"]),
        "avg_salary": to_int(raw["A11"]),
        "unemployment_pct_2023": to_float(raw["A12"]),
        "unemployment_pct_2024": to_float(raw["A13"]),
        "entrepreneurs_per_1000": to_int(raw["A14"]),
        "crimes_2023": to_int(raw["A15"]),
        "crimes_2024": to_int(raw["A16"]),
    })


def clean_clients():
    raw = read_raw("client")
    return pd.DataFrame({
        "client_id": to_int(raw["client_id"]),
        "gender": raw["birth_number"].map(gender_from),
        "birth_date": raw["birth_number"].map(birth_date_from),
        "district_id": to_int(raw["district_id"]),
    })


def clean_accounts():
    raw = read_raw("account")
    return pd.DataFrame({
        "account_id": to_int(raw["account_id"]),
        "district_id": to_int(raw["district_id"]),
        "statement_frequency": translate(raw["frequency"], STATEMENT_FREQUENCY),
        "opened_date": raw["date"].map(shift_date),
    })


def clean_account_users():
    raw = read_raw("disp")
    return pd.DataFrame({
        "account_user_id": to_int(raw["disp_id"]),
        "client_id": to_int(raw["client_id"]),
        "account_id": to_int(raw["account_id"]),
        "role": translate(raw["type"], ACCOUNT_USER_ROLE),
    })


def clean_cards():
    raw = read_raw("card")
    return pd.DataFrame({
        "card_id": to_int(raw["card_id"]),
        "account_user_id": to_int(raw["disp_id"]),
        "card_type": raw["type"],
        "issued_date": raw["issued"].map(shift_date),
    })


def clean_transactions():
    raw = read_raw("trans")
    return pd.DataFrame({
        "transaction_id": to_int(raw["trans_id"]),
        "account_id": to_int(raw["account_id"]),
        "transaction_date": raw["date"].map(shift_date),
        "direction": translate(raw["type"], TRANSACTION_DIRECTION),
        "operation": translate(raw["operation"], TRANSACTION_OPERATION),
        "amount": to_float(raw["amount"]),
        "balance_after": to_float(raw["balance"]),
        "category": translate(raw["k_symbol"], CATEGORY),
        "partner_bank": raw["bank"].replace({"": None}),
        "partner_account": raw["account"].replace({"": None, "0": None}),
    })


def clean_loans():
    raw = read_raw("loan")
    return pd.DataFrame({
        "loan_id": to_int(raw["loan_id"]),
        "account_id": to_int(raw["account_id"]),
        "granted_date": raw["date"].map(shift_date),
        "amount": to_int(raw["amount"]),
        "duration_months": to_int(raw["duration"]),
        "monthly_payment": to_float(raw["payments"]),
        "status": translate(raw["status"], LOAN_STATUS),
    })


def clean_standing_orders():
    raw = read_raw("order")
    return pd.DataFrame({
        "order_id": to_int(raw["order_id"]),
        "account_id": to_int(raw["account_id"]),
        "recipient_bank": raw["bank_to"],
        "recipient_account": raw["account_to"],
        "amount": to_float(raw["amount"]),
        "category": translate(raw["k_symbol"], CATEGORY),
    })


def save_database(tables):
    """Create a fresh data/ledgermind.db: build the tables from schema.sql, then fill them."""
    if DB_PATH.exists():
        DB_PATH.unlink()  # start from an empty database every time
    connection = sqlite3.connect(DB_PATH)
    connection.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    for name, table in tables.items():
        table.to_sql(name, connection, if_exists="append", index=False)
    connection.commit()

    # Safety check: every link (REFERENCES) must point to a row that really exists.
    broken_links = connection.execute("PRAGMA foreign_key_check").fetchall()
    if broken_links:
        raise ValueError(f"Broken links found, for example: {broken_links[:5]}")

    # Read the row counts back FROM the database, to prove the data is really saved.
    print(f"Saved {DB_PATH}")
    print()
    print("Table               Rows")
    for name in tables:
        rows = connection.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
        print(f"{name:<16} {rows:>9,}")
    connection.close()


def main():
    print("Cleaning the raw files...")
    tables = {
        "districts": clean_districts(),
        "clients": clean_clients(),
        "accounts": clean_accounts(),
        "account_users": clean_account_users(),
        "cards": clean_cards(),
        "transactions": clean_transactions(),
        "loans": clean_loans(),
        "standing_orders": clean_standing_orders(),
    }
    print("Adding the made-up merchant layer...")
    tables["merchants"] = make_merchants()
    tables["card_payments"] = make_card_payments(
        tables["transactions"], tables["account_users"], tables["cards"], tables["merchants"]
    )
    print("Saving to the database...")
    save_database(tables)


if __name__ == "__main__":
    main()