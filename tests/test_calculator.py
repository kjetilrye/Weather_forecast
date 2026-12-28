from python_project_template.calculator import add, subtract


def test_add() -> None:
    assert add(2, 3) == 5


def test_subtract() -> None:
    assert subtract(10, 4) == 6


def test_add_negative_numbers() -> None:
    assert add(-5, 3) == -2
