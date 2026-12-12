# pcb-power-automated-testing
Python-based automated testing and monitoring system for solar/grid battery PCB testing using Siemens LOGO! PLC and Modbus TCP.

Automated test station for a solar charging brick. It drives a Siemens LOGO! PLC over Modbus TCP, switches the power paths through a set of relays, measures voltage and current, and grades each stage as PASS or FAIL. Every run is saved to a CSV file.

-It includes a Graphical Interface for Test Selection

Setup
1. Get all files into one folder

Download all 10 files and put them in the same new folder.
If they're already on GitHub, open the repo, click Code → Download ZIP, then right-click the ZIP and choose Extract All.
Make sure ui.py, test_engine.py, Modbus.py, config.py and your runner file (main2.py) are all in that one folder.

2. Install Python and the library (once)
Open the terminal with Ctrl+` and run:
python -m pip install pymodbus

3. Connect the LOGO!

Plug the LOGO! and your computer into the same network, using an Ethernet cable or the same switch or router.
Set your computer's IP to the same range as the LOGO!.

4. Set your PLC address

Open config.py.
Set PLC_IP to the LOGO!'s IP address and PLC_PORT to 502.
Save the file.


5. Run it

In the terminal, run: python ui.py
Pick a test in Test Mode, or leave it on ALL (Full Sequence).
Click START TEST and watch the readings turn green, amber or red.
Click STOP to end it safely at any time.


Features

-Full sequence or single test: run every stage in order, or pick one (Solar, Grid, Discharge, Short-circuit).

-Live dashboard: colour-coded voltage, current and power readings (green = pass, amber = settling, red = fail), relay lamps for Q1 to Q8, a sequence timeline and an event log.

-Automatic grading: each stage is checked against voltage, current and power limits after a settling period. A stage needs enough settled samples to pass.
Safety built in:
-All coils are switched off before and after every run, even if the program crashes.
-Relays are switched on and off in  order.
-Interlock faults

A Stop button aborts safely.
Communication tolerance: a few Modbus read errors are logged and retried. Too many in a row abort the run.
CSV logging: every sample is written with timestamp, relay states, readings, result and notes.

