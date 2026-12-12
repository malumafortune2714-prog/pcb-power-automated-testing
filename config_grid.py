"""configuration settings for the grid charge Test(Auto window + Independent V10.3 & V10.4)."""

NAME = "GRID"
ENABLED = True

# Full-sequence schedule (driven by V10.0 / Coil 80)
ON_AT = 40.0
OFF_AT = 70.0
RELAYS = ("Q2", "Q4")


COILS = [83, 84]        # Independent test mode:V10.3 (Coil 83) & V10.4 (Coil 84)
SINGLE_DURATION = 30.0
SETTLE_TIME = 2.6


CH_VOLTAGE = 1          # 1=VW2/AI2
CH_SHUNT = 2            # 2=VW4/AI3

# Voltage divider resistors (Ohms): 1k top, 1k bottom
R_TOP = 2000.0
R_BOT = 1000.0

# Pass / fail limits
V_MIN = 11.1
V_MAX = 12.0
W_MIN = 30.0
W_MAX = 60.0
CHECK_POWER = False