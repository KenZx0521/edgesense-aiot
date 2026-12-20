#!/bin/sh
set -eu
umask 077
for name in simulator controller observer; do
    echo "$name:$C_SECRET-$name"
done > /tmp/c.pass
mosquitto_passwd -U /tmp/c.pass
exec mosquitto -c /config/mosquitto.conf
