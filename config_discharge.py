"""configuration settings for the battery/load discharge test"""

NAME = "DISCHARGE"
ENABLED = True

ON_AT = 75.0
OFF_AT = 95.0
RELAYS = ("Q6", "Q7", "Q8")

COIL = 86       # To switch off/ON NI7 (V10.6 -> Coil 86)
COILS = [86]
SINGLE_DURATION = 20.0
SETTLE_TIME = 2.6

CH_VOLTAGE = 3          #3=VW6/AI4
CH_SHUNT = 2            #2=VW4/AI3

# Voltage divider resistors (Ohms)
R_TOP = 1000.0
R_BOT = 1000.0

# Pass / fail limits
V_MIN = 10.5
V_MAX = 13.0
I_MIN = 0.50
CHECK_POWER = False
W_MIN = 0.0
W_MAX = 60.0