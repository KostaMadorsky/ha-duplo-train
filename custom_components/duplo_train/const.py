"""Constants for the LEGO DUPLO Train integration."""

DOMAIN = "duplo_train"

CONF_SYSTEM_TYPE = "system_type"
CONF_ENABLED = "enabled"
# The hub's permanent address, which identifies a train across its changing Bluetooth addresses.
CONF_HUB_MAC = "hub_mac"

# Minimum gap between connection attempts started by advertisements.
RECONNECT_INTERVAL = 10.0
# Pause after subscribing before the first write; the hub drops commands sent
# immediately after bonding.
SETTLE_DELAY = 0.5
# Frames kept for diagnostics.
FRAME_HISTORY = 200
# Battery percentage at or below which "Battery low" turns on, unless the hub's
# own low-voltage alert has already said so.
LOW_BATTERY_PERCENT = 20

# Sending a custom sound: the whole transfer, one reply from the hub, and the
# wait for its next block request (it asks again every 0.5 s after a loss).
UPLOAD_TIMEOUT = 120.0
UPLOAD_REPLY_TIMEOUT = 5.0
UPLOAD_BLOCK_TIMEOUT = 10.0
