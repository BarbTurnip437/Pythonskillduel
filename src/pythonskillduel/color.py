__all__ = [
    "BOLD",
    "DIM",
    "BLACK",
    "WHITE",
    "CYAN",
    "YELLOW",
    "RED",
    "MAGENTA",
    "GREEN",
    "BG_BLACK",
    "BG_CYAN",
    "BG_YELLOW",
    "BG_WHITE",
    "RESET",
]

BOLD = "\033[1m"
DIM = "\033[90m"
BLACK = "\033[30m"
WHITE = "\033[97m"
CYAN = "\033[96m"
YELLOW = "\033[93m"
RED = "\033[91m"
MAGENTA = "\033[95m"
GREEN = "\033[92m"

BG_BLACK = "\033[40m"
BG_CYAN = "\033[46m"
BG_YELLOW = "\033[43m"
BG_WHITE = "\033[47m"

RESET = f"\033[0m{BG_BLACK}{WHITE}"
