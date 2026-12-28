from .calculator import add, subtract


def main() -> None:
    """Entry point for the application."""
    print("Python Project Template")
    print("-----------------------")
    print(f"10 + 5 = {add(10, 5)}")
    print(f"10 - 5 = {subtract(10, 5)}")
