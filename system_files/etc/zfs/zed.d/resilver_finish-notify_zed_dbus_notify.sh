#!/bin/bash

# Path to the D-Bus client script
DBUS_CLIENT="/opt/45drives/houston/houston-notify"
LOG_TAG="zfs-zed-resilver"

log_msg() {
  logger -t "$LOG_TAG" -- "$*" 2>/dev/null || true
}

# Extract ZFS event details
EVENT_CLASS="resilver_finish"
EVENT_POOL="${ZEVENT_POOL:-Unknown}"
EVENT_STATE="${ZEVENT_POOL_HEALTH:-Unknown}"  # Pool-wide health
EVENT_ERRORS="${ZEVENT_ERRORS:-0}"
EVENT_REPAIRED="${ZEVENT_REPAIRED:-0}"
EVENT_POOL_GUID="${ZEVENT_POOL_GUID:-Unknown}"
EVENT_DURATION="${ZEVENT_DURATION:-Unknown}"  # Resilver duration (if available)
EVENT_TIMESTAMP=$(date '+%Y-%m-%d %H:%M:%S')  # Use current time

# Determine resilver status message
if [[ "$EVENT_ERRORS" -gt 0 ]]; then
  IMPACT_MESSAGE="The ZFS resilver process has completed, but errors were detected. Some data may be corrupted or unrecoverable."
  RECOMMENDATION="Investigate the affected disks and consider replacing any failing devices. If corruption is detected, restore from backups if necessary."
  URGENCY="WARNING"
else
  IMPACT_MESSAGE="The ZFS resilver process has completed successfully with no detected errors."
  RECOMMENDATION="No immediate action is required. Regular resilvers help maintain data redundancy and system stability."
  URGENCY="SUCCESS"
fi


# Construct Subject & User-Friendly Email Message
EMAIL_SUBJECT="ZFS Resilver Completed: Pool $EVENT_POOL - $URGENCY"

EMAIL_MESSAGE=$(cat <<EOF
====================================================
ZFS RESILVER COMPLETION REPORT - POOL: $EVENT_POOL
====================================================

$IMPACT_MESSAGE

----------------------------------------------------
Resilver Details
----------------------------------------------------
- Pool Name: $EVENT_POOL
- Pool GUID: $EVENT_POOL_GUID
- Pool State: $EVENT_STATE
- Errors Found: $EVENT_ERRORS
- Errors Repaired: $EVENT_REPAIRED
- Resilver Duration: $EVENT_DURATION
- Timestamp: $EVENT_TIMESTAMP

----------------------------------------------------
Recommended Actions
----------------------------------------------------
1. Check the detailed resilver report using:

   zpool status $EVENT_POOL

2. If errors were found:
   - Identify which disks encountered errors.
   - Consider replacing degraded or failing drives.
   - Verify data integrity using backups if necessary.

3. If all is well:
   - No immediate action is needed.
   - Continue monitoring system health for future issues.

For further details, refer to system logs or ZFS documentation.
EOF
)

# Construct JSON message for forwarding to Houston UI
FORWARD_MESSAGE=$(jq -n \
  --arg timestamp "$EVENT_TIMESTAMP" \
  --arg event "$EVENT_CLASS" \
  --arg pool "$EVENT_POOL" \
  --arg state "$EVENT_STATE" \
  --arg pool_guid "$EVENT_POOL_GUID" \
  --argjson errors "$EVENT_ERRORS" \
  --argjson repaired "$EVENT_REPAIRED" \
  --arg duration "$EVENT_DURATION" \
  --arg subject "$EMAIL_SUBJECT" \
  --arg email_message "$EMAIL_MESSAGE" \
  '{timestamp: $timestamp, event: $event, pool: $pool, state: $state, pool_guid: $pool_guid, errors: $errors, repaired: $repaired, duration: $duration,subject: $subject, email_message: $email_message}')

# Send event notification to Houston UI
NOTIFY_OUT=$(python3 "$DBUS_CLIENT" "$FORWARD_MESSAGE" 2>&1)
FORWARD_STATUS=$?
if [ -n "$NOTIFY_OUT" ]; then
  log_msg "$NOTIFY_OUT"
fi

# Log final result
if [ "$FORWARD_STATUS" -eq 0 ]; then
  log_msg "[SUCCESS] Resilver event forwarded for pool '$EVENT_POOL'"
else
  log_msg "[ERROR] Failed to forward resilver event for pool '$EVENT_POOL' (exit $FORWARD_STATUS)"
fi

exit 0
