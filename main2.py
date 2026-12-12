"""
Command-line runner and PLC builder for full/individual tests.
"""
import argparse

import config as cfg
from Modbus import ModbusClass
from test_engine import TESTS, TestRunner


def build_plc():
    """Create the Modbus PLC connection object and set its addresses from config."""
    plc = ModbusClass(cfg.PLC_IP, cfg.PLC_PORT, cfg.UNIT_ID, cfg.TIMEOUT_S)
    plc.START_COIL = cfg.START_COIL
    plc.OUTPUT_START = cfg.OUTPUT_START
    plc.ANALOG_START = cfg.ANALOG_START
    plc.ANALOG_COUNT = cfg.ANALOG_COUNT
    return plc


def print_sample(s):
    """Print one live reading as a single formatted line."""
    print(
        f"[{s.elapsed:5.2f}s | {s.state:13s} exp {s.expected:13s}] Q={s.q} "
        f"V={s.volts:6.2f}V I={s.amps:6.3f}A P={s.watts:6.2f}W -> {s.result} ({s.note})"
    )


def print_summary(summary):
    """Print the final report: each stage's verdict, fault counts, and the overall result."""
    print("\n" + "-" * 60)
    for r in summary.tests.values():
        print(
            f"{r.name:13s}: {r.verdict}  avg V={r.avg_v:.2f}  I={r.avg_i:.3f}  "
            f"P={r.avg_w:.2f}  ({r.reason})"
        )
    print(f"Faults: {summary.faults}   Comm errors: {summary.comm_errors}")
    if summary.aborted:
        print(f"ABORTED: {summary.aborted}")
    print(f"OVERALL: {summary.overall}")
    print(f"Saved to {summary.csv_path}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--test", choices=["ALL", *TESTS], default="ALL")
    args = ap.parse_args()

    chosen_test = None if args.test == "ALL" else args.test
    plc = build_plc()
    summary = TestRunner(plc, on_sample=print_sample, target_test=chosen_test).run()
    print_summary(summary)
