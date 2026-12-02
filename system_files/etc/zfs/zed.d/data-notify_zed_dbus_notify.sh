#!/bin/bash

DBUS_CLIENT="/opt/45drives/houston/houston-notify"
LOG_TAG="zfs-zed-data-notify"

log_msg() {
  logger -t "$LOG_TAG" -- "$*" 2>/dev/null || true
}

EVENT_CLASS="${ZEVENT_SUBCLASS:-data_notify}"
EVENT_POOL="${ZEVENT_POOL:-Unknown}"
EVENT_STATE="${ZEVENT_POOL_HEALTH:-Unknown}"
EVENT_ERRORS="${ZEVENT_ERRORS:-0}"
EVENT_POOL_GUID="${ZEVENT_POOL_GUID:-Unknown}"
EVENT_TIMESTAMP=$(date '+%Y-%m-%d %H:%M:%S')
EVENT_HOST=$(hostname)

if ! [[ "$EVENT_ERRORS" =~ ^[0-9]+$ ]]; then
  EVENT_ERRORS=0
fi

EMAIL_SUBJECT="ZFS data notification: $EVENT_POOL ($EVENT_STATE)"
EMAIL_MESSAGE="ZFS data notification for pool $EVENT_POOL on $EVENT_HOST.
State: $EVENT_STATE
Errors: $EVENT_ERRORS
Pool GUID: $EVENT_POOL_GUID
Event: $EVENT_CLASS
Timestamp: $EVENT_TIMESTAMP"

MESSAGE=$(jq -n \
  --arg timestamp "$EVENT_TIMESTAMP" \
  --arg event "$EVENT_CLASS" \
  --arg pool "$EVENT_POOL" \
  --arg state "$EVENT_STATE" \
  --arg pool_guid "$EVENT_POOL_GUID" \
  --arg subject "$EMAIL_SUBJECT" \
  --arg email_message "$EMAIL_MESSAGE" \
  --argjson errors "$EVENT_ERRORS" \
  '{timestamp: $timestamp, event: $event, pool: $pool, state: $state, pool_guid: $pool_guid, errors: $errors, subject: $subject, email_message: $email_message}')

OUTPUT=$(python3 "$DBUS_CLIENT" "$MESSAGE" 2>&1)
STATUS=$?
if [ -n "$OUTPUT" ]; then
  log_msg "$OUTPUT"
fi

if [ "$STATUS" -ne 0 ]; then
  log_msg "[ERROR] Failed to forward data notification for pool '$EVENT_POOL' (exit $STATUS)"
fi

exit "$STATUS"
