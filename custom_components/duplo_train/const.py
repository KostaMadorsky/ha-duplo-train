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
