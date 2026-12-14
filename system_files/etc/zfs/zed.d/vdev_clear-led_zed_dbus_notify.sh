#!/bin/bash

# Path to the D-Bus client script
DBUS_CLIENT="/opt/45drives/houston/houston-notify"
LOG_TAG="zfs-zed-vdev-clear"

log_msg() {
  logger -t "$LOG_TAG" -- "$*" 2>/dev/null || true
}

# Log that the script was triggered
log_msg "[INFO] VDEV clear event detected"

# Extract event details
EVENT_CLASS="vdev_clear"
EVENT_POOL="${ZEVENT_POOL:-Unknown}"
EVENT_VDEV="${ZEVENT_VDEV_PATH:-Unknown}"
EVENT_VDEV_GUID="${ZEVENT_VDEV_GUID:-Unknown}"
EVENT_POOL_GUID="${ZEVENT_POOL_GUID:-Unknown}"
EVENT_TIMESTAMP=$(date '+%Y-%m-%d %H:%M:%S')  # Capture timestamp
EVENT_HOST=$(hostname)

# Ensure EVENT_POOL is set (required for valid notifications)
if [[ "$EVENT_POOL" == "Unknown" ]]; then
    log_msg "[ERROR] Missing EVENT_POOL - Notification aborted"
    exit 1
fi

# Generate an appropriate message
IMPACT_MESSAGE="A device in the ZFS pool '$EVENT_POOL' has been manually cleared. This may indicate previous errors were acknowledged, or a device issue has been resolved."
RECOMMENDATION="Monitor the device health closely to ensure no further errors occur."


# Construct Subject & User-Friendly Email Message
EMAIL_SUBJECT="ZFS Alert: Device Cleared in Pool '$EVENT_POOL'"

EMAIL_MESSAGE=$(cat <<EOF
====================================================
ZFS DEVICE CLEAR REPORT - POOL: $EVENT_POOL
====================================================

$IMPACT_MESSAGE

----------------------------------------------------
Device Details
----------------------------------------------------
- Pool Name: $EVENT_POOL
- Cleared Device: $EVENT_VDEV
- Device GUID: $EVENT_VDEV_GUID
- Pool GUID: $EVENT_POOL_GUID
- Timestamp: $EVENT_TIMESTAMP
- Host: $EVENT_HOST

----------------------------------------------------
Recommended Actions
----------------------------------------------------
1. Check the current pool status using:

   zpool status $EVENT_POOL

2. Monitor the cleared device for potential recurring errors:

   zpool events -v $EVENT_POOL

3. If issues persist:
   - Consider replacing the device if errors reappear.
   - Run a scrub to verify data integrity.

For further details, refer to system logs or ZFS documentation.
EOF
)
# Construct JSON message for forwarding to Houston UI
FORWARD_MESSAGE=$(jq -n \
  --arg timestamp "$EVENT_TIMESTAMP" \
  --arg event "$EVENT_CLASS" \
  --arg pool "$EVENT_POOL" \
  --arg vdev "$EVENT_VDEV" \
  --arg vdev_guid "$EVENT_VDEV_GUID" \
  --arg pool_guid "$EVENT_POOL_GUID" \
  --arg subject "$EMAIL_SUBJECT" \
  --arg email_message "$EMAIL_MESSAGE" \
  '{timestamp: $timestamp, event: $event, pool: $pool, vdev: $vdev, vdev_guid: $vdev_guid, pool_guid: $pool_guid,subject: $subject, email_message: $email_message}')


# Send event notification to Houston UI
NOTIFY_OUT=$(python3 "$DBUS_CLIENT" "$FORWARD_MESSAGE" 2>&1)
FORWARD_STATUS=$?
if [ -n "$NOTIFY_OUT" ]; then
  log_msg "$NOTIFY_OUT"
fi

# Log final result
if [ "$FORWARD_STATUS" -eq 0 ]; then
  log_msg "[SUCCESS] VDEV clear event forwarded for pool '$EVENT_POOL'"
else
  log_msg "[ERROR] Failed to forward VDEV clear event for pool '$EVENT_POOL' (exit $FORWARD_STATUS)"
fi

exit 0
