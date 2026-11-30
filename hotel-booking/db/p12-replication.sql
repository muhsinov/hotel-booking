-- Local Docker lab account. This password is shared with standby.sh.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hotel_replica') THEN
        CREATE ROLE hotel_replica WITH LOGIN REPLICATION PASSWORD 'hotel-replica';
    END IF;
END
$$;

SELECT pg_create_physical_replication_slot('hotel_replica', true)
WHERE NOT EXISTS (SELECT 1 FROM pg_replication_slots WHERE slot_name = 'hotel_replica');
