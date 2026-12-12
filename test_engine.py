import csv
import os
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from statistics import fmean

import config as cfg

TESTS = tuple(t.NAME for t in cfg.ENABLED_TESTS)
TEST_MAP = {t.NAME: t for t in cfg.ENABLED_TESTS}
ALL_RELAYS = ("Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7", "Q8")


@dataclass
class SampleRecord:
    elapsed: float
    state: str
    expected: str
    q: str
    volts: float
    amps: float
    watts: float
    result: str
    note: str


@dataclass
class StageResult:
    name: str
    verdict: str
    avg_v: float = 0.0
    avg_i: float = 0.0
    avg_w: float = 0.0
    samples: int = 0
    reason: str = ""


@dataclass
class TestSummary:
    tests: dict = field(default_factory=dict)
    faults: int = 0
    comm_errors: int = 0
    aborted: str = ""
    overall: str = "FAIL"
    csv_path: str = ""


def divider_multiplier(r_top: float, r_bot: float) -> float:
    """Return the factor that scales the pin voltage back up to the real voltage (resistor divider)."""
    if r_bot <= 0:
        return 1.0
    r_in = getattr(cfg, "LOGO_AI_IMPEDANCE_OHM", 80000.0)
    r_bot_eff = (r_bot * r_in) / (r_bot + r_in) if r_in > 0 else r_bot
    return (r_top + r_bot_eff) / r_bot_eff


def calc_volts(raw_counts: int, test_cfg) -> float:
    """Convert a raw analog reading into the real voltage."""
    pin_v = raw_counts * cfg.COUNTS_TO_VOLTS
    return pin_v * divider_multiplier(test_cfg.R_TOP, test_cfg.R_BOT)


def calc_amps(raw_shunt_counts: int) -> float:
    """Convert a raw shunt reading into current in amps."""
    shunt_v = raw_shunt_counts * cfg.COUNTS_TO_VOLTS
    if cfg.SHUNT_OHM > 0 and cfg.SHUNT_GAIN > 0:
        return shunt_v / (cfg.SHUNT_GAIN * cfg.SHUNT_OHM)
    return 0.0


class TestRunner:
    def __init__(self, plc, stop_event=None, on_sample=None, target_test=None):
        """Set up the runner: choose which tests to run, which coils to trigger, and the CSV file path."""
        self.plc = plc
        self.stop_event = stop_event or threading.Event()
        self.on_sample = on_sample
        self.target_test = target_test if target_test in TEST_MAP else None

        if self.target_test:
            t_cfg = TEST_MAP[self.target_test]
            self.active_configs = [t_cfg]
            self.run_duration = float(getattr(t_cfg, "SINGLE_DURATION", 30.0))
            raw_coils = getattr(t_cfg, "COILS", [getattr(t_cfg, "COIL", cfg.START_COIL)])
            self.trigger_coils = [int(c) for c in raw_coils]
        else:
            self.active_configs = list(cfg.ENABLED_TESTS)
            self.run_duration = float(cfg.SEQUENCE_DURATION)
            self.trigger_coils = [int(cfg.START_COIL)]

        os.makedirs(cfg.RESULTS_DIR, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        tag = self.target_test.lower() if self.target_test else "full"
        self.csv_path = os.path.join(cfg.RESULTS_DIR, f"peco_{tag}_{stamp}.csv")

    def _sleep(self, seconds: float):
        """Pause for the given seconds (ignores zero or negative values)."""
        if seconds > 0:
            time.sleep(seconds)

    def _apply_config_overrides(self):
        """Copy the address settings from config onto the PLC object."""
        for attr, val in (
            ("START_COIL", int(cfg.START_COIL)),
            ("SHORT_CIRCUIT_COIL", int(getattr(cfg, "SHORT_CIRCUIT_COIL", 85))),
            ("DISCHARGE_COIL", int(getattr(cfg, "DISCHARGE_COIL", 86))),
            ("OUTPUT_START", int(cfg.OUTPUT_START)),
            ("OUTPUT_COUNT", 8),
            ("ANALOG_START", int(cfg.ANALOG_START)),
            ("ANALOG_COUNT", int(cfg.ANALOG_COUNT)),
        ):
            if hasattr(self.plc, attr):
                setattr(self.plc, attr, val)

    def _write_single_coil(self, coil_addr: int, state: bool):
        """Turn one coil on or off using whichever write method the PLC object supports."""
        coil_addr = int(coil_addr)
        if coil_addr == int(getattr(cfg, "SHORT_CIRCUIT_COIL", 85)) and hasattr(self.plc, "WriteShortCircuit"):
            self.plc.WriteShortCircuit(state)
            return
        if coil_addr == int(getattr(cfg, "DISCHARGE_COIL", 86)) and hasattr(self.plc, "WriteDischarge"):
            self.plc.WriteDischarge(state)
            return
        if hasattr(self.plc, "WriteCoil"):
            self.plc.WriteCoil(coil_addr, state)
            return
        if hasattr(self.plc, "START_COIL"):
            self.plc.START_COIL = coil_addr
        self.plc.WriteStartStop(state)

    def _all_known_coils(self) -> list[int]:
        """Return a sorted list of every coil any test could use."""
        all_coils = {
            int(cfg.START_COIL),
            int(getattr(cfg, "SHORT_CIRCUIT_COIL", 85)),
            int(getattr(cfg, "DISCHARGE_COIL", 86)),
        }
        for t in cfg.ENABLED_TESTS:
            for c in getattr(t, "COILS", [getattr(t, "COIL", cfg.START_COIL)]):
                all_coils.add(int(c))
        return sorted(all_coils)

    def _safe_deenergize_all(self):
        """Turn all coils off, ignoring errors so every coil gets tried."""
        for idx, coil_addr in enumerate(reversed(self.trigger_coils)):
            try:
                self._write_single_coil(coil_addr, False)
                if idx + 1 < len(self.trigger_coils):
                    self._sleep(getattr(cfg, "STAGE_RELAY_DELAY_S", 0.5))
            except Exception:
                pass

        for coil_addr in self._all_known_coils():
            try:
                self._write_single_coil(coil_addr, False)
            except Exception:
                pass

    def _safe_energize_target(self):
        """Turn the target test's coils on one at a time with a short delay."""
        stagger_s = float(getattr(cfg, "STAGE_RELAY_DELAY_S", 0.5))
        for idx, coil_addr in enumerate(self.trigger_coils):
            self._write_single_coil(coil_addr, True)
            if idx + 1 < len(self.trigger_coils):
                self._sleep(stagger_s)

    def _expected_stage(self, elapsed: float) -> str:
        """Return which stage should be running at this elapsed time."""
        if self.target_test:
            return self.target_test
        for t in self.active_configs:
            if t.ON_AT <= elapsed < t.OFF_AT:
                return t.NAME
        if self.active_configs and elapsed < self.active_configs[0].ON_AT:
            return "PRE_SOLAR"
        if self.active_configs and elapsed >= self.active_configs[-1].OFF_AT:
            return "POST_STAGE"
        return "DEAD_TIME"

    def _detect_active_test(self, snap: dict, elapsed: float) -> str:
        """Work out which stage is actually running from the relay states, or FAULT if interlocked relays are on."""
        q1, q2, q3, q4 = snap.get("Q1", 0), snap.get("Q2", 0), snap.get("Q3", 0), snap.get("Q4", 0)
        q5 = snap.get("Q5", 0)
        q_discharge_any = any(snap.get(r, 0) for r in ("Q6", "Q7", "Q8"))
        if (q1 and q2) or (q3 and q4) or (q5 and q_discharge_any):
            return "FAULT"

        active_relays = {r for r in ALL_RELAYS if snap.get(r, 0) == 1}
        if not active_relays:
            return self._expected_stage(elapsed)

        for t in self.active_configs:
            if set(t.RELAYS) == active_relays:
                return t.NAME
        for t in self.active_configs:
            if set(t.RELAYS).issubset(active_relays):
                return t.NAME
        for t in self.active_configs:
            if active_relays & set(t.RELAYS):
                return t.NAME
        return "UNKNOWN"

    def run(self) -> TestSummary:
        """Run the whole test: read the PLC in a loop, grade each sample, log to CSV, and return the summary."""
        self._apply_config_overrides()
        if not self.plc.Connect():
            raise ConnectionError(f"Could not connect to PLC at {cfg.PLC_IP}:{cfg.PLC_PORT}")

        active_names = tuple(t.NAME for t in self.active_configs)
        summary = TestSummary(csv_path=self.csv_path)
        data = {name: {"v": [], "i": [], "w": [], "fails": 0} for name in active_names}
        active_stage = None
        stage_t0 = 0.0
        consec_errors = 0
        safety_delay = float(getattr(cfg, "SAFETY_DELAY_S", 2.0))

        try:
            with open(self.csv_path, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow([
                    "time", "elapsed_s", "state", "expected", "q_q1_q8",
                    "q1", "q2", "q3", "q4", "q5", "q6", "q7", "q8",
                    "volts", "amps", "watts", "result", "note"
                ])

                self._safe_deenergize_all()
                self._sleep(safety_delay)

                if self.stop_event.is_set():
                    summary.aborted = "Stopped by user"
                else:
                    t0 = time.monotonic()
                    self._safe_energize_target()

                    while not self.stop_event.is_set():
                        elapsed = time.monotonic() - t0
                        if elapsed > self.run_duration:
                            break

                        exp = self._expected_stage(elapsed)
                        try:
                            snap = self.plc.ReadLivePLC()
                            consec_errors = 0
                        except Exception as exc:
                            consec_errors += 1
                            summary.comm_errors += 1
                            rec = SampleRecord(
                                elapsed, "?", exp, "????????", 0.0, 0.0, 0.0, "COMM_ERROR", str(exc)
                            )
                            if self.on_sample:
                                self.on_sample(rec)
                            if consec_errors >= cfg.MAX_COMM_ERRORS:
                                summary.aborted = "Too many consecutive Modbus read errors"
                                break
                            self._sleep(cfg.SAMPLE_PERIOD)
                            continue

                        q_bits = [int(bool(snap.get(r, 0))) for r in ALL_RELAYS]
                        q_str = "".join(str(b) for b in q_bits)
                        st = self._detect_active_test(snap, elapsed)

                        if st != active_stage:
                            active_stage = st
                            stage_t0 = elapsed
                        stage_elapsed = elapsed - stage_t0

                        regs = [snap["AI1"], snap["AI2"], snap["AI3"], snap["AI4"]]
                        t_cfg = TEST_MAP.get(st, self.active_configs[0])
                        volts = calc_volts(regs[t_cfg.CH_VOLTAGE], t_cfg)
                        amps = calc_amps(regs[t_cfg.CH_SHUNT])
                        watts = volts * amps

                        result, note = self._evaluate(st, exp, elapsed, stage_elapsed, volts, amps, watts)

                        if st == "FAULT":
                            summary.faults += 1
                        elif st in data and result in ("PASS", "FAIL"):
                            data[st]["v"].append(volts)
                            data[st]["i"].append(amps)
                            data[st]["w"].append(watts)
                            if result == "FAIL":
                                data[st]["fails"] += 1

                        writer.writerow([
                            datetime.now().isoformat(timespec="seconds"),
                            f"{elapsed:.2f}", st, exp, q_str,
                            *q_bits,
                            f"{volts:.2f}", f"{amps:.3f}", f"{watts:.2f}", result, note,
                        ])
                        f.flush()

                        if self.on_sample:
                            self.on_sample(SampleRecord(elapsed, st, exp, q_str, volts, amps, watts, result, note))

                        self._sleep(cfg.SAMPLE_PERIOD)

                    if self.stop_event.is_set():
                        summary.aborted = "Stopped by user"

        finally:
            self._safe_deenergize_all()
            self._sleep(safety_delay)
            self.plc.Disconnect()

        for name in active_names:
            summary.tests[name] = self._build_stage_result(name, data[name])

        all_passed = all(r.verdict == "PASS" for r in summary.tests.values())
        summary.overall = "PASS" if (all_passed and summary.faults == 0 and not summary.aborted) else "FAIL"
        return summary

    def _evaluate(self, st: str, exp: str, elapsed: float, stage_elapsed: float, volts: float, amps: float, watts: float):
        """Grade one sample and return (result, note): PASS, FAIL, SETTLING, SWITCHING or IDLE."""
        if st == "FAULT":
            return "FAIL", "Interlock fault (Q1&Q2, Q3&Q4, or Q5&Q6-Q8 active)"

        if st != exp:
            if self.target_test and elapsed <= cfg.SWITCH_TOLERANCE:
                return "SWITCHING", f"Starting {self.target_test} (coils {self.trigger_coils})"
            for t in self.active_configs:
                if abs(elapsed - t.ON_AT) <= cfg.SWITCH_TOLERANCE or abs(elapsed - t.OFF_AT) <= cfg.SWITCH_TOLERANCE:
                    return "SWITCHING", f"Transitioning ({st} vs {exp})"
            return "FAIL", f"Unexpected state {st} during {exp}"

        t_cfg = TEST_MAP.get(st)
        settle_s = getattr(t_cfg, "SETTLE_TIME", cfg.SETTLE_TIME) if t_cfg else cfg.SETTLE_TIME
        if st in TEST_MAP and stage_elapsed < settle_s:
            return "SETTLING", f"Settling ({stage_elapsed:.1f}s / {settle_s:.1f}s)"

        if t_cfg:
            if not (t_cfg.V_MIN <= volts <= t_cfg.V_MAX):
                return "FAIL", f"{st} voltage {volts:.2f}V outside {t_cfg.V_MIN}-{t_cfg.V_MAX}V"
            if hasattr(t_cfg, "I_MIN") and amps < t_cfg.I_MIN:
                return "FAIL", f"{st} current {amps:.2f}A below {t_cfg.I_MIN}A"
            if t_cfg.CHECK_POWER and not (t_cfg.W_MIN <= watts <= t_cfg.W_MAX):
                return "FAIL", f"{st} power {watts:.1f}W outside {t_cfg.W_MIN}-{t_cfg.W_MAX}W"
            return "PASS", f"{st} within limits"

        return "IDLE", "Outputs off"

    def _build_stage_result(self, name: str, stats: dict) -> StageResult:
        """Average a stage's settled samples and give it a final PASS or FAIL."""
        n = len(stats["v"])
        if n < cfg.MIN_GRADED_SAMPLES:
            return StageResult(
                name=name,
                verdict="FAIL",
                samples=n,
                reason=f"Only {n} settled samples (min {cfg.MIN_GRADED_SAMPLES})",
            )
        avg_v = fmean(stats["v"])
        avg_i = fmean(stats["i"])
        avg_w = fmean(stats["w"])
        if stats["fails"] == 0:
            return StageResult(name, "PASS", avg_v, avg_i, avg_w, n, f"All {n} settled samples passed")
        return StageResult(
            name, "FAIL", avg_v, avg_i, avg_w, n,
            f"{stats['fails']} of {n} settled samples out of limits"
        )
