from collections.abc import Sequence
from typing import Any, Literal, Optional, TypedDict, Union

TimeUnit = Literal["ns", "us", "ms", "s", "m", "min", "h", "d"]
TimeDuration = Union[str, Sequence[Union[float, TimeUnit]]]
I18NStringSet = dict[str, str]
Text = Union[str, I18NStringSet]
Color = Union[str, list[float]]
ThemeColorInput = Union[str, dict[str, str]]


class ThemeColor(TypedDict):
    light: Optional[str]
    dark: Optional[str]


class CCPC26ProblemLayout(TypedDict):
    revealedProblemIndexes: list[int]
    hiddenProblemIndexes: list[int]


class _RankValueRequired(TypedDict):
    rank: Optional[int]


class RankValue(_RankValueRequired, total=False):
    segmentIndex: Optional[int]


CalculatedSolutionTetrad = list[Any]
Ranklist = dict[str, Any]
RanklistRow = dict[str, Any]
RankProblemStatus = dict[str, Any]
Marker = dict[str, Any]
