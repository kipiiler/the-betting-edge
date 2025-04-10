import enum

class GameStatus(enum.Enum):
    NOT_STARTED = "NOT STARTED"
    IN_PROGRESS = "RUNNING"
    COMPLETED = "DONE"
    NON_EXISTENT = "NON EXISTENT"