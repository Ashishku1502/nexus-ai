def average(numbers: list[float]) -> float:
    return sum(numbers) / len(numbers)  # BUG: crashes with ZeroDivisionError on empty list
