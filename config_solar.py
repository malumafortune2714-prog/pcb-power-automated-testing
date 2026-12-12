"""Solar charging test parameters (Auto window + Independent V10.1 & V10.2)."""

NAME = "SOLAR"
ENABLED = True

# Full-sequence schedule driven by V10.0 / Coil 80
ON_AT = 5.0
OFF_AT = 35.0
RELAYS = ("Q1", "Q3")

# Independent test mode: V10.1 (Coil 81)/V10.2 (Coil 82)
COILS = [81, 82]
SINGLE_DURATION = 300.0
SETTLE_TIME = 2.6

CH_VOLTAGE = 0
CH_SHUNT = 2

# Voltage divider resistors
R_TOP = 2000.0
R_BOT = 1000.0

# Pass / fail limits
V_MIN = 23.4
V_MAX = 24.0
W_MIN = 42.0
W_MAX = 50.0
CHECK_POWER = True