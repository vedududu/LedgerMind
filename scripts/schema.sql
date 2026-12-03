-- LedgerMind Demo Bank: the structure of the database.
-- Each table lists its columns and their types, its ID column (PRIMARY KEY)
-- and its links to other tables (REFERENCES).
-- Dates are TEXT in YYYY-MM-DD format. Money is in rupees.

CREATE TABLE districts (
    district_id            INTEGER PRIMARY KEY,
    district_name          TEXT NOT NULL,
    region                 TEXT NOT NULL,
    population             INTEGER NOT NULL,
    urban_pct              REAL NOT NULL,
    avg_salary             INTEGER NOT NULL,
    unemployment_pct_2023  REAL,
    unemployment_pct_2024  REAL NOT NULL,
    entrepreneurs_per_1000 INTEGER NOT NULL,
    crimes_2023            INTEGER,
    crimes_2024            INTEGER NOT NULL
);

CREATE TABLE clients (
    client_id   INTEGER PRIMARY KEY,
    gender      TEXT NOT NULL,
    birth_date  TEXT NOT NULL,
    district_id INTEGER NOT NULL REFERENCES districts (district_id)
);

CREATE TABLE accounts (
    account_id          INTEGER PRIMARY KEY,
    district_id         INTEGER NOT NULL REFERENCES districts (district_id),
    statement_frequency TEXT NOT NULL,
    opened_date         TEXT NOT NULL
);

CREATE TABLE account_users (
    account_user_id INTEGER PRIMARY KEY,
    client_id       INTEGER NOT NULL REFERENCES clients (client_id),
    account_id      INTEGER NOT NULL REFERENCES accounts (account_id),
    role            TEXT NOT NULL
);

CREATE TABLE cards (
    card_id         INTEGER PRIMARY KEY,
    account_user_id INTEGER NOT NULL REFERENCES account_users (account_user_id),
    card_type       TEXT NOT NULL,
    issued_date     TEXT NOT NULL
);

CREATE TABLE transactions (
    transaction_id   INTEGER PRIMARY KEY,
    account_id       INTEGER NOT NULL REFERENCES accounts (account_id),
    transaction_date TEXT NOT NULL,
    direction        TEXT NOT NULL,
    operation        TEXT NOT NULL,
    amount           REAL NOT NULL,
    balance_after    REAL NOT NULL,
    category         TEXT,
    partner_bank     TEXT,
    partner_account  TEXT
);

CREATE TABLE loans (
    loan_id         INTEGER PRIMARY KEY,
    account_id      INTEGER NOT NULL REFERENCES accounts (account_id),
    granted_date    TEXT NOT NULL,
    amount          INTEGER NOT NULL,
    duration_months INTEGER NOT NULL,
    monthly_payment REAL NOT NULL,
    status          TEXT NOT NULL
);

CREATE TABLE standing_orders (
    order_id          INTEGER PRIMARY KEY,
    account_id        INTEGER NOT NULL REFERENCES accounts (account_id),
    recipient_bank    TEXT NOT NULL,
    recipient_account TEXT NOT NULL,
    amount            REAL NOT NULL,
    category          TEXT
);

-- Indexes work like the index at the back of a book: they make common look-ups fast.
CREATE INDEX idx_transactions_account_date ON transactions (account_id, transaction_date);
CREATE INDEX idx_account_users_client      ON account_users (client_id);
CREATE INDEX idx_account_users_account     ON account_users (account_id);
CREATE INDEX idx_cards_account_user        ON cards (account_user_id);
CREATE INDEX idx_loans_account             ON loans (account_id);
CREATE INDEX idx_standing_orders_account   ON standing_orders (account_id);


-- ===== MADE-UP (synthetic) layer: see scripts/synthetic_merchants.py =====
-- The real data has no merchant names, so these two tables are invented for the demo.

CREATE TABLE merchants (
    merchant_id       INTEGER PRIMARY KEY,
    merchant_name     TEXT NOT NULL,
    merchant_category TEXT NOT NULL
);

CREATE TABLE card_payments (
    transaction_id INTEGER PRIMARY KEY REFERENCES transactions (transaction_id),
    card_id        INTEGER NOT NULL REFERENCES cards (card_id),
    merchant_id    INTEGER NOT NULL REFERENCES merchants (merchant_id)
);

CREATE INDEX idx_card_payments_card     ON card_payments (card_id);
CREATE INDEX idx_card_payments_merchant ON card_payments (merchant_id);