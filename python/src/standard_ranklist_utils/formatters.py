import math
import re
from collections.abc import Sequence
from decimal import Decimal
from sys import float_info
from typing import Callable, Union

from .types import TimeDuration, TimeUnit

NumberLike = Union[int, float, str]


_UNIT_NS = {
    "ns": 1,
    "us": 1_000,
    "ms": 1_000_000,
    "s": 1_000_000_000,
    "m": 60_000_000_000,
    "min": 60_000_000_000,
    "h": 3_600_000_000_000,
    "d": 86_400_000_000_000,
}
_DURATION = re.compile(r"(-?)(\d+):([0-5]\d):([0-5]\d)(?:\.(\d{1,9}))?", re.ASCII)


def parse_time_duration(time: TimeDuration) -> tuple[float, TimeUnit]:
    """Return the value and declared unit of an SRK duration."""
    if isinstance(time, str):
        match = _DURATION.fullmatch(time)
        if not match:
            raise ValueError(f"Invalid source time duration {time}")
        sign, hours, minutes, seconds, fraction = match.groups("")
        whole = int(hours) * 3600 + int(minutes) * 60 + int(seconds)
        group = (len(fraction) + 2) // 3
        value = whole * (1000**group) + int(fraction.ljust(group * 3, "0") or 0)
        if value > float_info.max:
            raise ValueError(f"Invalid source time value {time}")
        return (-value if sign else value), ("s", "ms", "us", "ns")[group]
    if not isinstance(time, Sequence) or len(time) != 2:
        raise ValueError("Invalid source time duration")
    value, unit = time
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not -float_info.max <= value <= float_info.max:
        raise ValueError(f"Invalid source time value {value}")
    if not isinstance(unit, str) or unit not in _UNIT_NS:
        raise ValueError(f"Invalid source time unit {unit}")
    return value, unit


def format_time_duration(
    time: TimeDuration,
    target_unit: TimeUnit = "ms",
    fmt: Callable[[float], float] = lambda number: number,
) -> float:
    """Convert a tuple or signed H:MM:SS[.fraction] duration. Milliseconds retain raw precision."""
    value, unit = parse_time_duration(time)
    if not isinstance(target_unit, str) or target_unit not in _UNIT_NS:
        raise ValueError(f"Invalid target time unit {target_unit}")
    source, target = _UNIT_NS[unit], _UNIT_NS[target_unit]
    if source <= target:
        result = value if source == target else value / (target // source)
    else:
        # Keep decimal tuple values exact when converting into finer units.
        scale = source // target
        result = value * scale if isinstance(value, int) or value.is_integer() else float(Decimal(str(value)) * scale)
    return result if target_unit == "ms" else fmt(result)


def pre_zero_fill(num: int, size: int) -> str:
    if num >= 10**size:
        return str(num)
    text = ("0" * size) + str(num)
    return text[len(text) - size :]


def sec_to_time_str(second: float, *, fill_hour: bool = False, show_day: bool = False) -> str:
    if second < 0:
        return "--"
    sec = second
    days = 0
    if show_day:
        days = math.floor(sec / 86400)
        sec %= 86400
    hours = math.floor(sec / 3600)
    sec %= 3600
    minutes = math.floor(sec / 60)
    sec %= 60
    seconds = math.floor(sec)
    day_text = f"{days}D " if show_day and days >= 1 else ""
    hour_text = pre_zero_fill(hours, 2) if fill_hour else str(hours)
    return f"{day_text}{hour_text}:{pre_zero_fill(minutes, 2)}:{pre_zero_fill(seconds, 2)}"


def number_to_alphabet(number: NumberLike) -> str:
    n = int(float(number))
    radix = 26
    count = 1
    power = radix
    while n >= power:
        n -= power
        count += 1
        power *= radix
    result = []
    while count > 0:
        result.append(chr((n % radix) + 65))
        n = math.trunc(n / radix)
        count -= 1
    return "".join(reversed(result))


def alphabet_to_number(alphabet: str) -> int:
    if not isinstance(alphabet, str) or not alphabet:
        return -1
    chars = list(reversed(alphabet.upper()))
    radix = 26
    power = 1
    result = -1
    for char in chars:
        result += (ord(char) - 65) * power + power
        power *= radix
    return result
