#!/bin/bash

# Path to the D-Bus client script
DBUS_CLIENT="/opt/45drives/houston/houston-notify"
LOG_TAG="zfs-zed-vdev-attach"

log_msg() {
  logger -t "$LOG_TAG" -- "$*" 2>/dev/null || true
}

# Log that the script was triggered
log_msg "[INFO] VDEV attach event detected"

# Extract event details
EVENT_CLASS="vdev_attach"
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
IMPACT_MESSAGE="A new device has been successfully attached to the ZFS pool '$EVENT_POOL'. This may have been done to expand storage capacity or improve redundancy."
RECOMMENDATION="Verify the new device is functioning correctly and update any documentation if necessary."



# Construct Subject & User-Friendly Email Message
EMAIL_SUBJECT="ZFS Alert: New Device Attached to Pool '$EVENT_POOL'"

EMAIL_MESSAGE=$(cat <<EOF
====================================================
ZFS VDEV ATTACH REPORT - POOL: $EVENT_POOL
====================================================

$IMPACT_MESSAGE

----------------------------------------------------
Device Details
----------------------------------------------------
- Pool Name: $EVENT_POOL
- Newly Attached Device: $EVENT_VDEV
- Device GUID: $EVENT_VDEV_GUID
- Pool GUID: $EVENT_POOL_GUID
- Timestamp: $EVENT_TIMESTAMP
- Host: $EVENT_HOST

----------------------------------------------------
Recommended Actions
----------------------------------------------------
1. Verify the new device is functioning properly:

   zpool status $EVENT_POOL

2. If redundancy was improved, ensure the mirror or RAID configuration is correct.

3. If this was an expansion:
   - Check if the added storage space is now available.
   - Run 'zpool list' to confirm the updated pool size.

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
  log_msg "[SUCCESS] VDEV attach event forwarded for pool '$EVENT_POOL'"
else
  log_msg "[ERROR] Failed to forward VDEV attach event for pool '$EVENT_POOL' (exit $FORWARD_STATUS)"
fi

exit 0
