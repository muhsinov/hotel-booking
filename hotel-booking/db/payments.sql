-- P12b: the payments database - a second PostgreSQL, standing in for the system that holds the
-- guests' money. PostgreSQL runs this file once, when the payments database is first created.

-- What each guest has. Nobody may spend money they do not have.
CREATE TABLE accounts (
    guest_email text PRIMARY KEY,
    balance     numeric(10,2) NOT NULL CHECK (balance >= 0)
);

-- The deposits taken. One per reservation: a second one for R101 is refused.
CREATE TABLE payments (
    reservation_id text PRIMARY KEY,
    guest_email    text NOT NULL,
    amount         numeric(10,2) NOT NULL CHECK (amount > 0)
);

-- The same four accounts as STARTING_BALANCES in hotel_booking/payments/internal.py.
INSERT INTO accounts (guest_email, balance) VALUES
    ('maya@example.com', 500),
    ('omar@example.com', 500),
    ('nora@example.com', 500),
    ('ali@example.com',  100);

-- P10's tools/burst.py books 30 nights as guest@example.com (120 EUR each), so it needs a large account.
INSERT INTO accounts (guest_email, balance) VALUES ('guest@example.com', 100000);
