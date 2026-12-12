import argparse
import csv
from dataclasses import dataclass


@dataclass
class Reading:
    time_s: float
    outgoing_requested: bool
    incoming_requested: bool
    outgoing_confirmed_open: bool


def check_changeover(readings, minimum_gap_s=2.0):
    """Check one recorded changeover and return a list of failure messages (empty means pass)."""
    failures = []

    if not readings or not readings[0].outgoing_requested:
        return ["Start recording while the outgoing source is requested."]

    outgoing_off_at = None
    incoming_seen = False

    for reading in readings:
        if reading.outgoing_requested and reading.incoming_requested:
            failures.append(f"{reading.time_s:.2f}s: Both sources requested.")

        if not reading.outgoing_requested:
            if outgoing_off_at is None:
                outgoing_off_at = reading.time_s
        else:
            outgoing_off_at = None

        if reading.incoming_requested:
            if not reading.outgoing_confirmed_open:
                failures.append(
                    f"{reading.time_s:.2f}s: Incoming source requested "
                    "before the outgoing contactor was confirmed open."
                )

            if not incoming_seen and outgoing_off_at is not None:
                gap = reading.time_s - outgoing_off_at
                if gap + 1e-9 < minimum_gap_s:
                    failures.append(
                        f"{reading.time_s:.2f}s: Observed gap was "
                        f"{gap:.2f}s. Expected at least {minimum_gap_s:.2f}s."
                    )

            incoming_seen = True

    if not incoming_seen:
        failures.append("The incoming source never switched on.")

    return failures


def read_trace(path, direction):
    """Read a recorded CSV and return a list of Reading objects for the chosen direction."""
    # I3 confirms solar open. I4 confirms grid open.
    if direction == "solar-to-grid":
        outgoing, incoming, feedback = "q1", "q2", "i3"
    else:
        outgoing, incoming, feedback = "q2", "q1", "i4"

    with open(path, newline="", encoding="utf-8-sig") as file:
        return [
            Reading(
                time_s=float(row["time_s"]),
                outgoing_requested=row[outgoing].strip() == "1",
                incoming_requested=row[incoming].strip() == "1",
                outgoing_confirmed_open=row[feedback].strip() == "1",
            )
            for row in csv.DictReader(file)
        ]


def main():
    """Parse command-line options, check the recorded CSV, and return an exit code (0 pass, 1 fail)."""
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--csv", required=True, help="CSV file with time_s,q1,q2,i3,i4 columns"
    )
    parser.add_argument(
        "--direction",
        choices=["solar-to-grid", "grid-to-solar"],
        default="solar-to-grid",
    )
    parser.add_argument("--minimum-gap", type=float, default=2.0)
    args = parser.parse_args()

    readings = read_trace(args.csv, args.direction)
    failures = check_changeover(readings, args.minimum_gap)
    if failures:
        for failure in failures:
            print(f"FAIL | {failure}")
        return 1

    print(f"PASS | {args.direction}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
