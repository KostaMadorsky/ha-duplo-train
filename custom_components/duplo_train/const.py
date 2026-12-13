"""Constants for the LEGO DUPLO Train integration."""

DOMAIN = "duplo_train"

CONF_SYSTEM_TYPE = "system_type"
CONF_ENABLED = "enabled"
# The hub's permanent address, which identifies a train across its changing Bluetooth addresses.
CONF_HUB_MAC = "hub_mac"
# The train's body colour. The cab card tints itself with it, so it's clear which
# train a card drives; "none" keeps the card grey.
CONF_COLOUR = "colour"
TRAIN_COLOURS = ["none", "yellow", "green", "red", "blue", "orange", "purple", "pink"]

# Minimum gap between connection attempts started by advertisements.
RECONNECT_INTERVAL = 10.0
# Pause after subscribing before the first write; the hub drops commands sent
# immediately after bonding.
SETTLE_DELAY = 0.5
# Gap between the requests sent right after connecting.
SETUP_WRITE_GAP = 0.05
# Wait for the hub to confirm the sensor subscriptions, and how many times to send
# unconfirmed ones again.
SUBSCRIBE_CONFIRM_TIMEOUT = 1.5
SUBSCRIBE_RETRIES = 3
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

# Sending a custom sound to the train is turned off. Upload custom sounds with
# the LEGO DUPLO app for now.
#
# Findings (2026-12-13):
# - The upload itself works: sound.py builds the app's image byte for byte, and
#   two uploads straight from a PC (Windows, 244-byte blocks) played on the
#   purple tile.
# - Through Home Assistant it failed. Sends to both trains at once through the
#   ESPHome Bluetooth proxy ran for the full two minutes without completing,
#   most likely because the proxy's link couldn't carry the 244-byte blocks the
#   train asks for (Windows reported an MTU of 23 even when it worked, so the
#   reported MTU can't be trusted either way). The retries then failed because
#   the trains were already waiting in update mode.
# - A half-finished upload leaves the train in update mode: no sounds, its
#   light blinking, and the LEGO app offering an "update". The app's update
#   repaired one train. Uploading a complete sound from the PC afterwards did
#   not repair the other.
# Before turning this back on: read the proxy's real MTU without touching the
# train, refuse to start unless the train's block size fits, send to one train
# at a time, close update mode properly after any failure, and test on one
# train with the LEGO app ready to repair it.
SOUND_UPLOAD_ENABLED = False
