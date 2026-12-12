"""Shared hardware, scaling, safety delays, and sampling settings."""
import config_solar as SOLAR
import config_grid as GRID
import config_discharge as DISCHARGE
import config_short_circuit as SHORT_CIRCUIT



PLC_IP = "192.168.200.2"
PLC_PORT = 502
UNIT_ID = 1
TIMEOUT_S = 3.0

START_COIL = 80                # NI1 -> V10.0 -Start Full Sequence
SHORT_CIRCUIT_COIL = 85        # NI6 -> V10.5 -Start Short Circuit Test
DISCHARGE_COIL = 86            # NI7 -> V10.6 -Start Discharge Test

OUTPUT_START = 8192
OUTPUT_COUNT = 8
ANALOG_START = 0
ANALOG_COUNT = 4

# Scaling
COUNTS_TO_VOLTS = 0.01
LOGO_AI_IMPEDANCE_OHM = 80000.0
SHUNT_OHM = 0.05
SHUNT_GAIN = 82.0

# Safety & Relay Delays
SAFETY_DELAY_S = 2.0           # before start & after stop Test
STAGE_RELAY_DELAY_S = 0.5      # Delay between multi-coil triggers

# Sampling & Timing
SAMPLE_PERIOD = 5.0
SETTLE_TIME = 2.6               #Time taken before measuring after a switch of operation
SWITCH_TOLERANCE = 2.0          # Margin between expected and actual switching relays
MIN_GRADED_SAMPLES = 3
MAX_COMM_ERRORS = 2

ALL_TEST_CONFIGS = [SOLAR, GRID, DISCHARGE, SHORT_CIRCUIT]
ENABLED_TESTS = [t for t in ALL_TEST_CONFIGS if t.ENABLED]
SEQUENCE_DURATION = max((t.OFF_AT for t in ENABLED_TESTS), default=110.0) + 5.0 #5s buffer

RESULTS_DIR = "results"