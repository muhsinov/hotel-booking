#!/usr/bin/env bash
set -euo pipefail

parent="$(dirname "$PGDATA")"
install -d -o postgres -g postgres -m 0700 "$parent"
passfile="$parent/hotel-replica.pgpass"
install -o postgres -g postgres -m 0600 /dev/null "$passfile"
printf '%s\n' 'db:5432:replication:hotel_replica:hotel-replica' > "$passfile"

if [[ ! -s "$PGDATA/PG_VERSION" ]]; then
    staging="$(mktemp -d "$parent/basebackup.XXXXXX")"
    trap 'rm -rf -- "$staging"' EXIT
    chown postgres:postgres "$staging"
    conninfo="host=db port=5432 user=hotel_replica passfile=$passfile application_name=hotel_replica"
    until gosu postgres pg_basebackup -d "$conninfo" -D "$staging" -R -X stream -S hotel_replica --checkpoint=fast; do
        echo "Waiting for the primary and the hotel_replica slot."
        sleep 2
    done
    mv -T "$staging" "$PGDATA"
    trap - EXIT
fi

# P12b: a standby must allow at least as many prepared transactions as the primary, or it stops replaying.
exec docker-entrypoint.sh postgres -c hot_standby=on -c max_prepared_transactions=10
