# Two databases, one booking

Run on 5 December 2026 in a throwaway Compose project (`hotel-p12b-lab`, fresh volumes), with `psql` fed
through `docker compose exec -T`: each command block below was one `psql` session, so "the app dies"
means the session ended without COMMIT.

## One after the other (Step 2)

Omar books R8 for the night of 24 December: booking R901 and a deposit of 120 EUR.

| Moment | Hotel database | Payments database |
|--------|----------------|-------------------|
| Both pieces of work done | R901 written, not committed | 120 taken from Omar, payment written, not committed |
| The hotel database commits | R901 committed: everybody can see it | still not committed |
| The app dies before the second COMMIT | R901 Confirmed | the transaction is rolled back: no payment (`payments_for_r901` = 0), Omar still has 500.00 |

A booking with no payment. Nothing anywhere records that the two belonged together, so nothing will
ever finish the second half. The only repair is by hand - `DELETE FROM reservations WHERE id = 'R901'` -
and only if somebody notices.

## Promises first (Step 2)

The same booking, R902, with `PREPARE TRANSACTION` instead of `COMMIT`.

| Moment | Hotel database | Payments database |
|--------|----------------|-------------------|
| Both prepared | `booking-R902` in `pg_prepared_xacts`; `r902_visible` = 0 | `payment-R902` in `pg_prepared_xacts`; Omar still shows 500.00 |
| Both psql sessions closed | still prepared | still prepared |
| Decision written | `decisions`: R902 commit | - |
| COMMIT PREPARED on both | R902 Confirmed | 120.00 taken, Omar has 380.00 |

After the two `COMMIT PREPARED` statements `pg_prepared_xacts` was empty on both servers. The promises
outlived the sessions that made them: whoever comes back - you, or a restarted coordinator - can finish
the job, because each side is still holding its half.
