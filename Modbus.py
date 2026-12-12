from pymodbus.client import ModbusTcpClient


class ModbusClass:
    def __init__(self, ip: str, port: int = 502, unit_id: int = 1, timeout_s: float = 3.0):
        """Store the connection settings, create the Modbus client, and set default coil/register addresses."""
        self.ip = ip
        self.port = port
        self.unit_id = unit_id
        self.timeout_s = timeout_s
        self.client = ModbusTcpClient(host=self.ip, port=self.port, timeout=self.timeout_s)

        self.START_COIL = 80
        self.SHORT_CIRCUIT_COIL = 85
        self.DISCHARGE_COIL = 86

        self.OUTPUT_START = 8192
        self.OUTPUT_COUNT = 8
        self.ANALOG_START = 0
        self.ANALOG_COUNT = 4

    def Connect(self) -> bool:
        """Open the connection to the PLC and return True if it succeeded."""
        return bool(self.client.connect())

    def Disconnect(self):
        """Close the connection to the PLC, ignoring any error."""
        try:
            self.client.close()
        except Exception:
            pass

    def _with_unit(self, fn, address: int, **kwargs):
        """Call a pymodbus function with the unit ID, trying each parameter name different pymodbus versions use."""
        for kw in ("device_id", "slave", "unit"):
            try:
                return fn(address, **kwargs, **{kw: self.unit_id})
            except TypeError:
                continue
        return fn(address, **kwargs)

    def WriteCoil(self, coil_addr: int, state: bool) -> bool:
        """Turn one coil on or off, raising IOError if the write fails."""
        res = self._with_unit(self.client.write_coil, int(coil_addr), value=bool(state))
        if res is None or res.isError():
            raise IOError(f"Modbus write_coil failed at coil {coil_addr}")
        return True

    def WriteStartStop(self, state: bool) -> bool:
        """Turn the start coil on or off."""
        return self.WriteCoil(self.START_COIL, state)

    def WriteShortCircuit(self, state: bool) -> bool:
        """Turn the short-circuit coil on or off."""
        return self.WriteCoil(self.SHORT_CIRCUIT_COIL, state)

    def WriteDischarge(self, state: bool) -> bool:
        """Turn the discharge coil on or off."""
        return self.WriteCoil(self.DISCHARGE_COIL, state)

    def ReadLivePLC(self) -> dict:
        """Read relays Q1-Q8 and analog inputs AI1-AI4 and return them as one dictionary."""
        coils_res = self._with_unit(self.client.read_coils, self.OUTPUT_START, count=self.OUTPUT_COUNT)
        if coils_res is None or coils_res.isError():
            raise IOError("Modbus read_coils failed for Q1..Q8")

        regs_res = self._with_unit(
            self.client.read_holding_registers, self.ANALOG_START, count=self.ANALOG_COUNT
        )
        if regs_res is None or regs_res.isError():
            raise IOError("Modbus read_holding_registers failed for AI1..AI4")

        bits = list(coils_res.bits[:8])
        regs = list(regs_res.registers[:4])

        return {
            "Q1": int(bool(bits[0])) if len(bits) > 0 else 0,
            "Q2": int(bool(bits[1])) if len(bits) > 1 else 0,
            "Q3": int(bool(bits[2])) if len(bits) > 2 else 0,
            "Q4": int(bool(bits[3])) if len(bits) > 3 else 0,
            "Q5": int(bool(bits[4])) if len(bits) > 4 else 0,
            "Q6": int(bool(bits[5])) if len(bits) > 5 else 0,
            "Q7": int(bool(bits[6])) if len(bits) > 6 else 0,
            "Q8": int(bool(bits[7])) if len(bits) > 7 else 0,
            "AI1": int(regs[0]) if len(regs) > 0 else 0,
            "AI2": int(regs[1]) if len(regs) > 1 else 0,
            "AI3": int(regs[2]) if len(regs) > 2 else 0,
            "AI4": int(regs[3]) if len(regs) > 3 else 0,
        }
