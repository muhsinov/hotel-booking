# ADR-000 (optional in P01): the saved booking, not the message, is the truth

Status: proposed

Problem and requirement: customers judge whether they have a ticket from the screen or an email, but a
reply can be lost and an email can fail (F3 in Requirements.md).

Options considered:

1. Treat the confirmation email as the ticket.
2. Treat the saved booking record as the ticket; email is only a notification about it.

Choice and reasons: option 2. A failed or late email must not cancel a ticket, and a lost reply must not
cause a second booking. Support can always answer from the saved record.

What it makes harder: the app needs a "My bookings" lookup and an email status (sent / pending / failed).

Evidence and limitations: proposed only; nothing is built.

When to reconsider: if Claire requires a paid, emailed e-ticket as proof of entry.
