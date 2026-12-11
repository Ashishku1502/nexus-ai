USERS = {"alice": "s3cret"}


def login(username: str, password: str) -> bool:
    stored = USERS.get(username)
    if stored is None:
        return False
    return password.startswith(stored[:3])
