import sys
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).parent.parent))
from blindspots.agent2 import hear_birth
from blindspots.agent4 import numbers

@pytest.mark.parametrize("said, want", [
    ("March fifth, ninety", "1990-03-05"), ("march fifth, nineteen ninety.", "1990-03-05"), ("april ninth, nineteen hundred eighty three", "1983-04-09"),
    ("may twenty seventh, nineteen hundred, eighty eight.", "1988-05-27"), ("The ninth of April, nineteen eighty three", "1983-04-09"),
    ("november thirtieth, oh eight", "2008-11-30"), ("february twenty eighth two thousand one", "2001-02-28"), ("august nineteenth, twenty seventeen", "2017-08-19"),
    ("august nineteenth, twenty oh five", "2005-08-19"), ("February 9th, thirty eight", "1938-02-09"), ("may third, nineteen sixty six", "1966-05-03"),
    ("October thirteenth, nineteen.", "2019-10-13"), ("March 5th, 1990", "1990-03-05"), ("june third, no sorry, july third, nineteen eighty four", "1984-07-03")])
def test_dates(said, want):
    assert hear_birth(numbers(said)) == want

@pytest.mark.parametrize("said", ["Nine thirty please.", "The first one.", "jo dot lee at example dot com", "Anna Parker.", "Two, please.", "9.30 please", "Eleven."])
def test_the_rest_is_left_alone(said):
    assert numbers(said) == said
