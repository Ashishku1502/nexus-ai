USERS = {"alice@example.com": {"role": "admin"}, "bob@example.com": {"role": "dev"}}


def find_user(email: str) -> dict | None:
    return USERS.get(email)  # BUG: case-sensitive and ignores surrounding whitespace
