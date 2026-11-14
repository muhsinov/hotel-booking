# System context

Text version of our context sketch.

```text
            ask availability / book / my bookings
 Customer  ------------------------------------------->  +------------+
 (Alex)    <-------------------------------------------  |            |
            "8 left" / "Confirmed B17" / "Sold out"       |            |
                                                          |            |  send confirmation for B17
 Organiser ------ request Saturday entry list ----------> | Ticket app | -------------------------->  Email
 (Claire)  <----- saved confirmed bookings -------------  |            | <--------------------------  provider
                                                          |            |  sent / failed
 Support   ------ look up B17 ---------------------------> |            |
 (Daniel)  <----- saved booking + email status ----------  +------------+
                  (access policy: to agree)
```

| From | To | Message |
| --- | --- | --- |
| Customer | Ticket app | ask availability, book, open My bookings |
| Ticket app | Customer | available count, Confirmed + reference, Sold out, "checking your booking" |
| Claire | Ticket app | request a concert's confirmed entry list |
| Ticket app | Claire | the saved confirmed bookings for that concert |
| Daniel | Ticket app | look up a booking reference |
| Ticket app | Daniel | saved booking and email status |
| Ticket app | Email provider | send confirmation for a saved booking |
| Email provider | Ticket app | sent / failed |

The arrows describe communication only; they do not choose a framework or prove anything works.
