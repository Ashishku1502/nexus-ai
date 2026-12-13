def add_tag(tag: str, tags: list[str] = []) -> list[str]:  # BUG: mutable default argument
    tags.append(tag)
    return tags
