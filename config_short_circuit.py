"""Short-circuit protection test parameters NI6 / V10.5 -> Coil 85."""

NAME = "SHORT_CIRCUIT"
ENABLED = True

ON_AT = 100.0
OFF_AT = 140.0
RELAYS = ("Q5",)


COIL = 85           #NI6(V10.5 ->85)
COILS = [85]
SINGLE_DURATION = 30.0
SETTLE_TIME = 0.5

CH_VOLTAGE = 0          #0=VW0/AI1
CH_SHUNT = 2            # 2=VW4/AI3

# Voltage divider resistors (Ohms)
R_TOP = 2000.0
R_BOT = 1000.0

# Pass / fail limits
V_MIN = 0.0
V_MAX = 0.50
CHECK_POWER = False
W_MIN = 0.0
W_MAX = 999.0