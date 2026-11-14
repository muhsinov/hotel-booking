# API check: seven requests against PostgreSQL

Run on my laptop on 14 November 2026, against PostgreSQL 18.7 in Docker. Port 5432 is taken on this laptop,
so docker-compose.yml publishes PostgreSQL on 15432 and the app is started with `HOTEL_DB_PORT=15432`.

Start from an empty database, then start the app in a second terminal:

```text
docker compose down -v
docker compose up -d
$env:HOTEL_DB_PORT = "15432"   # Git Bash: export HOTEL_DB_PORT=15432
python main.py
```

Each request was run from the hotel-booking folder. curl.exe prints the body, then the status code. The
"Answer" block is what my run printed; ✓ means it is exactly the expected answer from the contract.

## 1. Search 12–14 Nov: R7 and R8 are free ✓

```text
curl.exe -s -w "
%{http_code}
" "http://localhost:5080/rooms/availability?checkIn=2026-11-12&checkOut=2026-11-14"
```

Answer:

```text
{"checkIn":"2026-11-12","checkOut":"2026-11-14","rooms":[{"number":"R7","type":"Standard"},{"number":"R8","type":"Deluxe"}],"next":null}
200
```

## 2. Maya books R7 for 12–14 Nov ✓

```text
curl.exe -s -w "
%{http_code}
" -X POST -H "Content-Type: application/json" --data "@docs/requests/maya-r7.json" http://localhost:5080/reservations
```

Answer:

```text
{"id":"R101","status":"Confirmed","notificationFailed":false}
201
```

## 3. Omar asks for R7 for 13–15 Nov: the night of the 13th is Maya's ✓

```text
curl.exe -s -w "
%{http_code}
" -X POST -H "Content-Type: application/json" --data "@docs/requests/omar-r7.json" http://localhost:5080/reservations
```

Answer:

```text
{"title":"Unavailable","status":409,"detail":"The room is booked for at least one night of this stay."}
409
```

## 4. Omar asks for R8 for 15–15 Nov: no night at all ✓

```text
curl.exe -s -w "
%{http_code}
" -X POST -H "Content-Type: application/json" --data "@docs/requests/omar-r8.json" http://localhost:5080/reservations
```

Answer:

```text
{"title":"InvalidDates","status":400,"detail":"checkOut must be after checkIn."}
400
```

## 5. Search 12–14 Nov again: only R8 is free ✓

```text
curl.exe -s -w "
%{http_code}
" "http://localhost:5080/rooms/availability?checkIn=2026-11-12&checkOut=2026-11-14"
```

Answer:

```text
{"checkIn":"2026-11-12","checkOut":"2026-11-14","rooms":[{"number":"R8","type":"Deluxe"}],"next":null}
200
```

## 6. Cancel R101 ✓

```text
curl.exe -s -w "
%{http_code}
" -X DELETE http://localhost:5080/reservations/R101
```

Answer:

```text

204
```

## 7. Cancel R101 a second time ✓

```text
curl.exe -s -w "
%{http_code}
" -X DELETE http://localhost:5080/reservations/R101
```

Answer:

```text
{"title":"NotFound","status":404,"detail":"There is no confirmed reservation R101."}
404
```

## Restart check: the booking survives

## 8. Maya books R7 for 12–14 Nov again ✓

```text
curl.exe -s -w "
%{http_code}
" -X POST -H "Content-Type: application/json" --data "@docs/requests/maya-r7.json" http://localhost:5080/reservations
```

Answer:

```text
{"id":"R102","status":"Confirmed","notificationFailed":false}
201
```

## 9. Stop the app and start it again

I stopped the app process and started `python main.py` again (with the same `HOTEL_DB_PORT`).

## 10. After the restart, search 12–14 Nov: R7 is still booked ✓

```text
curl.exe -s -w "
%{http_code}
" "http://localhost:5080/rooms/availability?checkIn=2026-11-12&checkOut=2026-11-14"
```

Answer:

```text
{"checkIn":"2026-11-12","checkOut":"2026-11-14","rooms":[{"number":"R8","type":"Deluxe"}],"next":null}
200
```

R7 is still booked after the restart: the reservation lives in PostgreSQL, not in the app's memory.

The reservations table afterwards:

```text
docker compose exec db psql -U hotel -d hotel -c "SELECT id, guest_name, room, check_in, check_out, status FROM reservations ORDER BY id;"

  id  | guest_name | room |  check_in  | check_out  |  status   
------+------------+------+------------+------------+-----------
 R101 | Maya       | R7   | 2026-11-12 | 2026-11-14 | Cancelled
 R102 | Maya       | R7   | 2026-11-12 | 2026-11-14 | Confirmed
(2 rows)
```
