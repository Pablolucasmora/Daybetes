"""The weight chart of the History (frontend_conventions.md §9.14)."""

import json
import re
from datetime import date, timedelta

from DayBetes_food.components.history.weight_trend import WeightModal, _smooth


def _numbers(path: str) -> list[tuple[float, float]]:
    values = [float(v) for v in re.findall(r"-?\d+(?:\.\d+)?", path)]
    return list(zip(values[0::2], values[1::2]))


def test_the_line_never_goes_back_in_time():
    # Unevenly spaced days, the case that bent the old curve backwards.
    coords = [(10.0, 50.0), (12.0, 20.0), (100.0, 90.0), (101.0, 30.0), (270.0, 60.0)]
    xs = [x for x, _ in _numbers(_smooth(coords))]
    assert xs == sorted(xs)


def test_the_line_does_not_go_past_its_weights():
    coords = [(0.0, 50.0), (10.0, 20.0), (200.0, 20.5), (210.0, 80.0)]
    ys = [y for _, y in _numbers(_smooth(coords))]
    assert min(ys) >= 20.0 and max(ys) <= 80.0


def test_a_finger_reads_each_weight_with_its_day(app_config):
    from fasthtml.common import to_xml

    day = date(2026, 1, 31)
    points = [(day - timedelta(days=n), 70 + n / 10) for n in (20, 9, 3, 0)]
    html = to_xml(WeightModal(points, day, day))
    data = json.loads(re.search(r"data-weight-chart='([^']+)'", html).group(1).replace("&quot;", '"'))
    assert [p[2] for p in data["points"]][-1] == "70.0 kg · 31 Jan"
    assert 'class="weight_scrub"' in html
