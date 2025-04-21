from enum import Enum as PyEnum

class SimulationMessageType(str, PyEnum):
    """
    Enum for simulation message types.
    """
    RUN = "RUN"