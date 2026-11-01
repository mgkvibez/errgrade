"""A small module whose messages range from useless to good."""


def load_config(path):
    if not path:
        raise ValueError("failed")
    if not path.exists():
        raise FileNotFoundError("missing {path}")
    if path.stat().st_size == 0:
        raise ValueError("config file is empty")
    return path.read_text()


def charge(amount, currency):
    if amount <= 0:
        raise ValueError(f"amount must be positive, got {amount}")
    if currency not in ("NGN", "USD"):
        raise ValueError("currency must be one of NGN, USD")
    if amount > 10_000_000:
        raise ValueError("amount is above the limit")
