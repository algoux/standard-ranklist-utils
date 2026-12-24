import copy
import math
import re
from decimal import Decimal
from typing import Any, Callable, Optional

from .constants import MIN_REGEN_SUPPORTED_VERSION
from .formatters import _UNIT_NS, format_time_duration
from .types import CalculatedSolutionTetrad, Ranklist, RanklistRow, TimeDuration, TimeUnit

DEFAULT_NO_PENALTY_RESULTS = ["FB", "AC", "?", "NOUT", "CE", "UKE", None]
FILTERABLE_USER_FIELDS = ["id", "name", "organization"]
GROUPABLE_USER_FIELDS = ["id", "name", "organization"]


def _js_round(value: float) -> int:
    # Adding 0.5 first would change odd integer nanoseconds above 2^52.
    lower = math.floor(value)
    return lower + 1 if value - lower >= 0.5 else lower


def _rounding_fn(name: Optional[str]) -> Callable[[float], float]:
    if name == "ceil":
        return math.ceil
    if name == "round":
        return _js_round
    return math.floor


SEMVER_RE = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
    r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?$",
    re.ASCII,
)


def _parse_semver(version: str) -> Optional[tuple[int, int, int, bool]]:
    if not isinstance(version, str) or len(version) > 256:
        return None
    match = SEMVER_RE.fullmatch(version.strip().removeprefix("v"))
    if not match:
        return None
    core = (int(match.group(1)), int(match.group(2)), int(match.group(3)))
    if max(core) > 2**53 - 1:
        return None
    prerelease = match.group(4)
    if prerelease and any(part.isdigit() and part.startswith("0") and len(part) > 1 for part in prerelease.split(".")):
        return None
    return (*core, bool(prerelease))


def _semver_gte(version: str, minimum: str) -> bool:
    parsed_version = _parse_semver(version)
    parsed_minimum = _parse_semver(minimum)
    if parsed_version is None or parsed_minimum is None:
        return False
    version_core = parsed_version[:3]
    minimum_core = parsed_minimum[:3]
    if version_core != minimum_core:
        return version_core > minimum_core
    if parsed_version[3] and not parsed_minimum[3]:
        return False
    return True


def _user_id(user: dict[str, Any]) -> str:
    if user.get("id"):
        return str(user["id"])
    name = user.get("name")
    if isinstance(name, str):
        return name
    import json

    return json.dumps(name, ensure_ascii=False, separators=(",", ":"))


def _sorter_config(ranklist: dict[str, Any]) -> dict[str, Any]:
    config = {
        "penalty": [20, "min"],
        "noPenaltyResults": DEFAULT_NO_PENALTY_RESULTS.copy(),
        "timeRounding": "floor",
    }
    config.update(copy.deepcopy(ranklist.get("sorter", {}).get("config", {}) or {}))
    return config


def can_regenerate_ranklist(ranklist: Ranklist) -> bool:
    """Return whether this version and sorter support replaying a solution timeline."""
    if not _semver_gte(ranklist.get("version", ""), MIN_REGEN_SUPPORTED_VERSION):
        return False
    return (ranklist.get("sorter") or {}).get("algorithm") == "ICPC"


def _status_solutions(status: dict[str, Any]) -> list[dict[str, Any]]:
    history = status.get("solutions") or []
    if history or status.get("result") not in ("AC", "FB") or status.get("time") is None:
        return history
    # Summary-only solves have no individual rejection times. Replay them at the recorded solve time.
    return [
        *({"result": "RJ", "time": status["time"]} for _ in range(1, status.get("tries") or 0)),
        {"result": status["result"], "time": status["time"]},
    ]


def get_sorted_calculated_raw_solutions(rows: list[RanklistRow]) -> list[CalculatedSolutionTetrad]:
    """Extract a chronological timeline, placing rejections before FB, AC and frozen results at equal times."""
    priority = {"FB": 998, "AC": 999, "?": 1000}
    timeline = []
    for row in rows:
        user_id = _user_id(row["user"])
        for index, status in enumerate(row["statuses"]):
            for solution in _status_solutions(status):
                timeline.append([user_id, index, solution["result"], solution["time"]])
    timeline.sort(key=lambda item: (format_time_duration(item[3], "ns"), priority.get(item[2], 0)))
    return timeline


def filter_solutions_until(
    solutions: list[CalculatedSolutionTetrad], time: TimeDuration
) -> list[CalculatedSolutionTetrad]:
    """Return the prefix of a sorted timeline up to and including the cutoff."""
    cutoff = format_time_duration(time, "ns")
    low, high = 0, len(solutions)
    while low < high:
        mid = (low + high) // 2
        if format_time_duration(solutions[mid][3], "ns") <= cutoff:
            low = mid + 1
        else:
            high = mid
    return solutions[:low]


def calculate_problem_statistics(ranklist: Ranklist) -> list[dict[str, int]]:
    """Count accepted and submitted totals per problem from row summaries."""
    statistics = [{"accepted": 0, "submitted": 0} for _ in ranklist["problems"]]
    for row in ranklist["rows"]:
        for count, status in zip(statistics, row["statuses"]):
            if not status:
                continue
            if status.get("result") in ("AC", "FB"):
                count["accepted"] += 1
            count["submitted"] += status.get("tries") or 0
    return statistics


_LEGACY = ("scoreValue.desc", "scoreTime.asc")
_CURRENT = (*_LEGACY, "lastAccepted.asc")


def _ranklist_sort_options(ranklist: dict[str, Any]) -> dict[str, Any]:
    sorter = ranklist.get("sorter") or {}
    if sorter.get("algorithm") == "score":
        config = sorter.get("config")
        criteria = config.get("sortCriteria") if isinstance(config, dict) else None
        if isinstance(criteria, (list, tuple)) and criteria and all(key in _LEGACY for key in criteria):
            return {"sortCriteria": criteria}
        return {"sortCriteria": ("scoreValue.desc",)}
    if sorter.get("algorithm") != "ICPC":
        return {"sortCriteria": _LEGACY}
    return {**(sorter.get("config") or {}), "version": ranklist.get("version")}


def _last_accepted(row: dict[str, Any], unit: TimeUnit) -> float:
    last = None
    for status in row.get("statuses") or []:
        if status.get("result") not in ("AC", "FB"):
            continue
        # Histories are chronological and can be more precise than the summary.
        first = next((s for s in status.get("solutions") or [] if s.get("result") in ("AC", "FB")), {})
        time = first.get("time")
        if time is None:
            time = status.get("time")
        if time is not None:
            accepted = format_time_duration(time, unit)
            last = accepted if last is None else max(last, accepted)
    return last if last is not None else 0


def _row_sort_key(options: dict[str, Any]) -> Callable[[dict[str, Any]], tuple[float, ...]]:
    version = options.get("version")
    criteria = options.get("sortCriteria") or (
        _CURRENT if version is None or _semver_gte(version, "0.4.0") else _LEGACY
    )
    precision = options.get("rankingTimePrecision")
    unit = precision or "ns"
    rounding = _rounding_fn(options.get("rankingTimeRounding"))

    def key(row: dict[str, Any]) -> tuple[float, ...]:
        score = row["score"]
        result = []
        for criterion in criteria:
            if criterion == "scoreValue.desc":
                result.append(-score["value"])
                continue
            if criterion == "scoreTime.asc":
                value = format_time_duration(score["time"], unit) if score.get("time") is not None else 0
            elif criterion == "lastAccepted.asc":
                value = _last_accepted(row, unit)
            else:
                raise ValueError(f"Unknown ICPC sort criterion {criterion}")
            # Apply rounding to each ranking time separately, including millisecond targets.
            result.append(rounding(value) if precision else value)
        return tuple(result)

    return key


def sort_rows(rows: list[dict[str, Any]], options: Optional[dict[str, Any]] = None) -> list[dict[str, Any]]:
    rows.sort(key=_row_sort_key(options or {}))
    return rows


def _problem_penalty_ns(time: Any, extra_tries: int, config: dict[str, Any]) -> float:
    precision = config.get("timePrecision")
    if precision:
        elapsed = _rounding_fn(config.get("timeRounding"))(format_time_duration(time, precision)) * _UNIT_NS[precision]
    else:
        elapsed = format_time_duration(time, "ns")
    return elapsed + extra_tries * format_time_duration(config["penalty"], "ns")


def _calculate_status_summary_from_solutions(
    solutions: list[dict[str, Any]], config: dict[str, Any], declared_tries: Optional[int] = None
) -> dict[str, Any]:
    summary: dict[str, Any] = {"result": None, "tries": 0}
    frozen = 0
    for solution in solutions:
        result = solution.get("result")
        if not result:
            continue
        is_no_penalty_result = result in (config.get("noPenaltyResults") or [])
        if result == "?":
            summary["result"] = "?"
            # Unresolved submissions count for display until the problem is solved.
            summary["tries"] += 1
            if is_no_penalty_result:
                frozen += 1
            continue
        if result in ("AC", "FB"):
            summary["result"] = result
            summary["time"] = solution.get("time")
            summary["tries"] += 1 - frozen
            break
        if is_no_penalty_result:
            continue
        summary["result"] = "RJ"
        summary["tries"] += 1
    # Unsolved histories may declare either all attempts or just penalty-bearing ones.
    if summary["result"] not in ("AC", "FB") and declared_tries == summary["tries"] - frozen:
        summary["tries"] = declared_tries
    return summary


def regenerate_ranklist_by_solutions(original_ranklist: dict[str, Any], solutions: list[list[Any]]) -> dict[str, Any]:
    if not can_regenerate_ranklist(original_ranklist):
        raise ValueError("The ranklist is not supported to regenerate")
    sorter_config = _sorter_config(original_ranklist)
    ranklist = {key: copy.deepcopy(value) for key, value in original_ranklist.items() if key != "rows"}
    ranklist["rows"] = []
    rows = []
    user_row_map: dict[str, dict[str, Any]] = {}
    problem_count = len(ranklist["problems"])
    for row in original_ranklist["rows"]:
        user_id = _user_id(row["user"])
        user_row_map[user_id] = {
            "user": copy.deepcopy(row["user"]),
            "score": {"value": 0},
            "statuses": [{"result": None, "solutions": []} for _ in range(problem_count)],
        }
    for user_id, problem_index, result, time in solutions:
        row = user_row_map.get(user_id)
        if not row:
            break
        row["statuses"][problem_index]["solutions"].append({"result": result, "time": time})

    for row in user_row_map.values():
        score_value = 0
        total_time_ns = 0
        for status in row["statuses"]:
            summary = _calculate_status_summary_from_solutions(status["solutions"], sorter_config)
            if summary["tries"]:
                status.update(summary)
            if status["result"] in ("AC", "FB"):
                score_value += 1
                total_time_ns += _problem_penalty_ns(status["time"], status["tries"] - 1, sorter_config)
        row["score"] = {"value": score_value, "time": [total_time_ns / _UNIT_NS["ms"], "ms"]}
        rows.append(row)
    ranklist["rows"] = sort_rows(rows, _ranklist_sort_options(original_ranklist))
    for problem, counts in zip(ranklist["problems"], calculate_problem_statistics(ranklist)):
        problem["statistics"] = {**(problem.get("statistics") or {}), **counts}
    return ranklist


def regenerate_rows_by_incremental_solutions(
    original_ranklist: dict[str, Any],
    solutions: list[list[Any]],
) -> list[dict[str, Any]]:
    if not can_regenerate_ranklist(original_ranklist):
        raise ValueError("The ranklist is not supported to regenerate")
    sorter_config = _sorter_config(original_ranklist)
    user_row_index_map = {_user_id(row["user"]): index for index, row in enumerate(original_ranklist["rows"])}
    rows = [copy.deepcopy(row) for row in original_ranklist["rows"]]
    for user_id, problem_index, result, time in solutions:
        row_index = user_row_index_map.get(user_id)
        if row_index is None:
            break
        row = rows[row_index]
        status = row["statuses"][problem_index]
        history = _status_solutions(status)
        solved = status.get("result") in ("AC", "FB")
        if solved and result in ("AC", "FB") and not any(s.get("result") in ("AC", "FB") for s in history):
            # A duplicate cannot supply the missing time of the first solve.
            if status.get("time") is None:
                continue
            history.append({"result": status["result"], "time": status["time"]})
        history.append({"result": result, "time": time})
        status["solutions"] = history
        if solved:
            continue
        if result == "?":
            status["result"] = result
            status["tries"] = (status.get("tries") or 0) + 1
            continue
        is_no_penalty = result in (sorter_config.get("noPenaltyResults") or [])
        if result in ("AC", "FB"):
            status["result"] = result
            status["time"] = time
            tries = status.get("tries") or 0
            no_penalty = sorter_config.get("noPenaltyResults") or []
            if "?" in no_penalty:
                frozen = sum(item.get("result") == "?" for item in history)
                if frozen:
                    # Some sources already omit frozen submissions from the declared tries.
                    rejected = sum(item.get("result") not in no_penalty for item in history[:-1])
                    tries = max(rejected, tries - frozen)
            status["tries"] = max(0, tries) + 1
            row["score"]["value"] += 1
            previous = row["score"].get("time")
            total_time_ns = format_time_duration(previous, "ns") if previous is not None else 0
            total_time_ns += _problem_penalty_ns(status["time"], status["tries"] - 1, sorter_config)
            row["score"]["time"] = [total_time_ns / _UNIT_NS["ms"], "ms"]
            continue
        if is_no_penalty:
            continue
        status["result"] = "RJ"
        status["tries"] = (status.get("tries") or 0) + 1
    return sort_rows(rows, _ranklist_sort_options(original_ranklist))


def _gen_row_ranks(rows: list[dict[str, Any]], options: dict[str, Any]) -> dict[str, list[Optional[int]]]:
    key = _row_sort_key(options)

    def gen_ranks(current_rows: list[dict[str, Any]]) -> list[int]:
        ranks: list[int] = [0] * len(current_rows)
        previous = None
        for index, row in enumerate(current_rows):
            current = key(row)
            if index == 0:
                ranks[index] = 1
            elif current == previous:
                ranks[index] = ranks[index - 1]
            else:
                ranks[index] = index + 1
            previous = current
        return ranks

    ranks = gen_ranks(rows)
    official_rows = []
    index_back_map = {}
    for index, row in enumerate(rows):
        if row["user"].get("official") is not False:
            index_back_map[index] = len(official_rows)
            official_rows.append(row)
    official_partial_ranks = gen_ranks(official_rows)
    official_ranks = [
        None if index not in index_back_map else official_partial_ranks[index_back_map[index]]
        for index in range(len(rows))
    ]
    return {"ranks": ranks, "officialRanks": official_ranks}


def _stringify(value: Any) -> str:
    if isinstance(value, dict):
        import json

        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return str(value)


def _gen_series_calc_fns(
    series: list[dict[str, Any]],
    rows: list[dict[str, Any]],
    ranks: list[int],
    official_ranks: list[Any],
):
    def fallback(_row: dict[str, Any], _index: int) -> dict[str, Any]:
        return {"rank": None, "segmentIndex": None}

    fns = []
    for series_config in series:
        rule = series_config.get("rule")
        if not rule:
            fns.append(fallback)
            continue
        preset = rule.get("preset")
        if preset == "Normal":
            options = rule.get("options") or {}

            def normal(row, index, options=options):
                if options.get("includeOfficialOnly") and row["user"].get("official") is False:
                    return {"rank": None, "segmentIndex": None}
                return {
                    "rank": official_ranks[index] if options.get("includeOfficialOnly") else ranks[index],
                    "segmentIndex": None,
                }

            fns.append(normal)
            continue
        if preset == "UniqByUserField":
            options = rule.get("options") or {}
            field = options.get("field")
            assigned = {}
            values = set()
            last_outer_rank = 0
            last_rank = 0
            for index, row in enumerate(rows):
                if options.get("includeOfficialOnly") and row["user"].get("official") is False:
                    continue
                is_valid = field in GROUPABLE_USER_FIELDS
                value = _stringify(row["user"].get(field))
                if not is_valid or (value and value not in values):
                    outer_rank = official_ranks[index] if options.get("includeOfficialOnly") else ranks[index]
                    if is_valid:
                        values.add(value)
                    if outer_rank != last_outer_rank:
                        last_outer_rank = outer_rank
                        last_rank = len(assigned) + 1
                        assigned[index] = last_rank
                    assigned[index] = last_rank

            def uniq(_row, index, assigned=assigned):
                return {"rank": assigned.get(index), "segmentIndex": None}

            fns.append(uniq)
            continue
        if preset == "ICPC":
            options = rule.get("options") or {}
            filtered_rows = [row for row in rows if row["user"].get("official") is not False]
            filtered_official_ranks = list(official_ranks)
            filters = []
            if options.get("filter"):
                filter_options = options["filter"]
                for filter_config in filter_options.get("byUserFields") or []:
                    field = filter_config.get("field")
                    pattern = filter_config.get("rule")
                    if field not in FILTERABLE_USER_FIELDS:
                        continue
                    try:
                        regexp = re.compile(pattern)
                    except re.error:
                        filters.append(lambda _row: False)
                        continue

                    def test(row, field=field, regexp=regexp):
                        value = row["user"].get(field)
                        if value is None:
                            return False
                        if isinstance(value, dict):
                            return any(regexp.search(str(item)) for item in value.values())
                        if isinstance(value, list):
                            return any(regexp.search(str(item)) for item in value)
                        return regexp.search(str(value)) is not None

                    filters.append(test)
                if filter_options.get("byMarker"):
                    marker = filter_options["byMarker"]

                    def marker_test(row, marker=marker):
                        user = row["user"]
                        if isinstance(user.get("markers"), list):
                            return marker in user["markers"]
                        return user.get("marker") == marker

                    filters.append(marker_test)
                if filters:
                    current_filtered_rows = []
                    filtered_official_ranks = [None] * len(filtered_official_ranks)
                    current_rank = 0
                    current_official_rank = 0
                    current_official_rank_old = 0
                    for index, row in enumerate(rows):
                        if all(test(row) for test in filters):
                            current_filtered_rows.append(row)
                            old_rank = official_ranks[index]
                            if old_rank is not None:
                                current_rank += 1
                                if current_official_rank_old != old_rank:
                                    current_official_rank = current_rank
                                    current_official_rank_old = old_rank
                                filtered_official_ranks[index] = current_official_rank
                    filtered_rows = [row for row in current_filtered_rows if row["user"].get("official") is not False]
            endpoint_rules = []
            no_tied = False
            if options.get("ratio"):
                ratio = options["ratio"]
                denominator = ratio.get("denominator", "all")
                if denominator == "submitted":
                    total = len(
                        [
                            row
                            for row in filtered_rows
                            if not all(status.get("result") is None for status in row["statuses"])
                        ]
                    )
                elif denominator == "scored":
                    total = len([row for row in filtered_rows if row["score"]["value"] > 0])
                else:
                    total = len(filtered_rows)
                acc_values = []
                for index, value in enumerate(ratio["value"]):
                    current = Decimal(str(value))
                    acc_values.append(current if index == 0 else acc_values[index - 1] + current)
                rounding = ratio.get("rounding", "ceil")
                endpoint_rules.append(
                    [
                        math.floor(float(value * total))
                        if rounding == "floor"
                        else _js_round(float(value * total))
                        if rounding == "round"
                        else math.ceil(float(value * total))
                        for value in acc_values
                    ]
                )
                if ratio.get("noTied"):
                    no_tied = True
            if options.get("count"):
                acc_values = []
                for index, value in enumerate(options["count"]["value"]):
                    acc_values.append((acc_values[index - 1] if index > 0 else 0) + value)
                endpoint_rules.append(acc_values)
                if options["count"].get("noTied"):
                    no_tied = True
            official_ranks_no_tied = []
            current_official_rank = 0
            for rank in filtered_official_ranks:
                if rank is None:
                    official_ranks_no_tied.append(None)
                else:
                    current_official_rank += 1
                    official_ranks_no_tied.append(current_official_rank)
            filtered_ids = {row["user"].get("id") for row in filtered_rows}

            def icpc(
                row,
                index,
                endpoint_rules=endpoint_rules,
                filtered_ids=filtered_ids,
                filtered_official_ranks=filtered_official_ranks,
                official_ranks_no_tied=official_ranks_no_tied,
                no_tied=no_tied,
                series_config=series_config,
            ):
                if row["user"].get("official") is False or row["user"].get("id") not in filtered_ids:
                    return {"rank": None, "segmentIndex": None}
                using_ranks = official_ranks_no_tied if no_tied else filtered_official_ranks
                segment_index = None
                for seg_index, _segment in enumerate(series_config.get("segments") or []):
                    rank_for_compare = 0 if using_ranks[index] is None else using_ranks[index]
                    if all(
                        seg_index < len(endpoints) and rank_for_compare <= endpoints[seg_index]
                        for endpoints in endpoint_rules
                    ):
                        segment_index = seg_index
                        break
                return {"rank": filtered_official_ranks[index], "segmentIndex": segment_index}

            fns.append(icpc)
            continue
        fns.append(fallback)
    return fns


def convert_to_static_ranklist(ranklist: Optional[dict[str, Any]]) -> Optional[dict[str, Any]]:
    if not ranklist:
        return ranklist
    row_ranks = _gen_row_ranks(ranklist["rows"], _ranklist_sort_options(ranklist))
    series_calc_fns = _gen_series_calc_fns(
        ranklist["series"],
        ranklist["rows"],
        row_ranks["ranks"],
        row_ranks["officialRanks"],
    )
    result = copy.deepcopy(ranklist)
    result["rows"] = []
    for index, row in enumerate(ranklist["rows"]):
        copied = copy.deepcopy(row)
        copied["rankValues"] = [fn(row, index) for fn in series_calc_fns]
        result["rows"].append(copied)
    return result
