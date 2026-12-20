#!/bin/sh
set -eu
umask 077
# The subscriber has no publish rights. Each simulator can only write its own
# telemetry, cycle, status and ACK topics. No account can publish commands.
echo "observer:$MQ_PASSWORD" > /tmp/mq.pass
echo 'user observer' > /tmp/mq.acl
for kind in telemetry cycle status ack; do
    echo "topic read edgesense/v1/+/$kind" >> /tmp/mq.acl
done
for i in $(seq 1 100); do
    device=$(printf 'sim-%03d' "$i")
    echo "$device:$SIM_PASSWORD-$device" >> /tmp/mq.pass
    echo "user $device" >> /tmp/mq.acl
    for kind in telemetry cycle status ack; do
        echo "topic write edgesense/v1/$device/$kind" >> /tmp/mq.acl
    done
done
mosquitto_passwd -U /tmp/mq.pass
exec mosquitto -c /config/mosquitto.conf
