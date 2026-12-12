#!/bin/sh
# Generates the stack's secrets once per Docker volume (D-014b, D-501).
# Runs in the one-shot "secrets-init" service before Postgres, backend,
# ingestion and gateway start. Never prints a secret value.
set -eu

dir=/run/s07-secrets
umask 022

rand() { od -An -tx1 -N"$1" /dev/urandom | tr -d ' \n'; }

# Existing values are kept: Postgres stores its password at first
# initialisation, so the password must stay stable for the volume's lifetime.
[ -s "$dir/db_password" ] || rand 24 > "$dir/db_password"
[ -s "$dir/operator_token" ] || rand 32 > "$dir/operator_token"
[ -s "$dir/run_id" ] || printf 's07-%s' "$(rand 8)" > "$dir/run_id"

pw=$(cat "$dir/db_password")
run=$(cat "$dir/run_id")

# Sourced by service entrypoints. An explicit PUBLIC_MQTT_RUN_ID
# (compose.external.yaml sets it from IOT_RUN_ID) wins over the generated one.
cat > "$dir/env.sh" <<EOF
export DATABASE_URL="postgresql://telemetry:$pw@postgres:5432/telemetry"
export PUBLIC_MQTT_RUN_ID="\${PUBLIC_MQTT_RUN_ID:-$run}"
EOF

echo "s07 secrets ready in $dir"
