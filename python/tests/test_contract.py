import copy
import json
import math
from pathlib import Path

import pytest

from standard_ranklist_utils import (
    EnumTheme,
    alphabet_to_number,
    calculate_problem_statistics,
    can_regenerate_ranklist,
    convert_to_static_ranklist,
    create_ranklist_patch_from_diagnostics,
    diagnose_ranklist,
    filter_solutions_until,
    format_time_duration,
    get_sorted_calculated_raw_solutions,
    number_to_alphabet,
    parse_time_duration,
    patch_ranklist,
    pre_zero_fill,
    regenerate_ranklist_by_solutions,
    regenerate_rows_by_incremental_solutions,
    resolve_color,
    resolve_contributor,
    resolve_style,
    resolve_text,
    resolve_theme_color,
    resolve_user_markers,
    sec_to_time_str,
    sort_rows,
)
from standard_ranklist_utils.constants import MIN_REGEN_SUPPORTED_VERSION, SRK_SUPPORTED_VERSIONS
from standard_ranklist_utils.ranklist import _ranklist_sort_options

FIXTURES = json.loads((Path(__file__).parent / "fixtures" / "contract-fixtures.json").read_text(encoding="utf-8"))


def make_ranklist(**overrides):
    ranklist = {
        "type": "general",
        "version": "0.3.9",
        "contest": {
            "title": "Contest",
            "startAt": "2026-01-01T00:00:00+08:00",
            "duration": [5, "h"],
        },
        "problems": [{"alias": "A"}, {"alias": "B"}],
        "series": [{"title": "Rank", "rule": {"preset": "Normal"}}],
        "rows": [],
        "sorter": {
            "algorithm": "ICPC",
            "config": {},
        },
    }
    ranklist.update(overrides)
    return ranklist


def make_row(user_id, score=None, statuses=None, user=None):
    return {
        "user": {"id": user_id, "name": user_id, **(user or {})},
        "score": score if score is not None else {"value": 0, "time": [0, "ms"]},
        "statuses": statuses
        if statuses is not None
        else [{"result": None, "solutions": []}, {"result": None, "solutions": []}],
    }


def test_constants_and_enums_match_js_contract():
    assert MIN_REGEN_SUPPORTED_VERSION == FIXTURES["constants"]["minRegenSupportedVersion"]
    assert SRK_SUPPORTED_VERSIONS == FIXTURES["constants"]["srkSupportedVersions"]
    assert EnumTheme.light.value == FIXTURES["constants"]["enumTheme"]["light"]
    assert EnumTheme.dark.value == FIXTURES["constants"]["enumTheme"]["dark"]


def test_formatters_match_js_contract():
    expected = FIXTURES["formatters"]

    assert format_time_duration([1.5, "h"], "min") == expected["formatTimeDuration"]["hoursToMinutes"]
    assert format_time_duration([61, "s"], "min", math.ceil) == expected["formatTimeDuration"]["secondsToMinutesCeil"]
    assert (
        format_time_duration([2, "s"], "ms", lambda _: 0)
        == expected["formatTimeDuration"]["secondsToMillisecondsIgnoresFormatter"]
    )

    assert format_time_duration([-1, "s"]) == -1000
    with pytest.raises(ValueError):
        format_time_duration([math.inf, "s"])
    with pytest.raises(ValueError):
        format_time_duration([1, "week"])
    with pytest.raises(ValueError):
        format_time_duration([1, "s"], "week")

    assert pre_zero_fill(7, 3) == expected["preZeroFill"]["short"]
    assert pre_zero_fill(1234, 3) == expected["preZeroFill"]["long"]
    assert sec_to_time_str(3661, fill_hour=True) == expected["secToTimeStr"]["fillHour"]
    assert sec_to_time_str(90061, show_day=True) == expected["secToTimeStr"]["showDay"]
    assert sec_to_time_str(-1) == expected["secToTimeStr"]["negative"]
    assert number_to_alphabet(0) == expected["alphabet"]["zero"]
    assert number_to_alphabet(25) == expected["alphabet"]["z"]
    assert number_to_alphabet(26) == expected["alphabet"]["aa"]
    assert number_to_alphabet("28") == expected["alphabet"]["acFromString"]
    assert number_to_alphabet(701) == expected["alphabet"]["zz"]
    assert number_to_alphabet(702) == expected["alphabet"]["aaa"]
    assert alphabet_to_number("A") == expected["alphabet"]["numberA"]
    assert alphabet_to_number("AA") == expected["alphabet"]["numberAA"]
    assert alphabet_to_number("ac") == expected["alphabet"]["numberLowerAc"]
    assert alphabet_to_number("") == expected["alphabet"]["numberEmpty"]


def test_resolvers_match_js_contract():
    expected = FIXTURES["resolvers"]

    assert resolve_text(None) == expected["text"]["undefined"]
    assert resolve_text("plain") == expected["text"]["plain"]
    assert (
        resolve_text({"fallback": "Fallback", "en-US": "English", "zh-CN": "中文"}, ["zh-CN"])
        == expected["text"]["zhCN"]
    )
    assert (
        resolve_text({"fallback": "Fallback", "en-US": "English", "zh-CN": "中文"}, ["en-GB"])
        == expected["text"]["enGB"]
    )
    assert resolve_text({"fallback": "Fallback", "zh-CN": "中文"}, ["zh-Hans-CN"]) == expected["text"]["zhHansCN"]
    assert resolve_text({"fallback": "Fallback", "en-US": "English"}, ["fr-FR"]) == expected["text"]["fallback"]
    assert resolve_text({"fallback": "Fallback", "en-US": ""}, ["en-US"]) == expected["text"]["emptyMatch"]

    assert resolve_contributor(None) == expected["contributor"]["missing"]
    assert resolve_contributor("Alice") == expected["contributor"]["nameOnly"]
    assert resolve_contributor("Bob <bob@example.com>") == expected["contributor"]["nameEmail"]
    assert resolve_contributor("bLue <mail@example.com> (https://example.com/)") == expected["contributor"]["full"]
    assert resolve_contributor("John Smith (https://example.com/)") == expected["contributor"]["nameUrl"]

    assert resolve_color("#123456") == expected["color"]["string"]
    assert resolve_color("") is None
    assert resolve_color([1, 2, 3, 0.5]) == expected["color"]["rgbaTuple"]
    assert resolve_theme_color("#abcdef") == expected["themeColor"]["single"]
    assert resolve_theme_color({"light": "#ffffff", "dark": "#000000"}) == expected["themeColor"]["pair"]
    assert resolve_style({"textColor": "#111111", "backgroundColor": "#eeeeee"}) == expected["style"]["explicit"]
    assert resolve_style({"backgroundColor": {"light": "#ffffff", "dark": "#000000"}}) == expected["style"]["auto"]
    assert resolve_style({"backgroundColor": "#00c000"}) == expected["style"]["autoGreen"]
    assert resolve_style({"backgroundColor": "#0c0"}) == expected["style"]["autoShortHex"]

    markers = [
        {"id": "official", "label": "Official", "style": "blue"},
        {"id": "girls", "label": "Girls", "style": "pink"},
    ]
    assert (
        resolve_user_markers({"id": "u1", "name": "U1", "marker": "official", "markers": ["girls", "none"]}, markers)
        == expected["markers"]["modernPrecedence"]
    )
    assert (
        resolve_user_markers({"id": "u2", "name": "U2", "marker": "official", "markers": []}, markers)
        == expected["markers"]["emptyModern"]
    )
    assert (
        resolve_user_markers({"id": "u2", "name": "U2", "marker": "official"}, markers) == expected["markers"]["legacy"]
    )
    assert (
        resolve_user_markers({"id": "u3", "name": "U3", "markers": ["girls"]}, None)
        == expected["markers"]["missingConfig"]
    )


def test_ranklist_helpers_match_js_contract():
    expected = FIXTURES["ranklist"]

    sorted_rows = sort_rows(
        [
            make_row("slow", {"value": 1, "time": [30, "min"]}),
            make_row("fast", {"value": 1, "time": [20, "min"]}),
            make_row("solved-more", {"value": 2, "time": [90, "min"]}),
        ]
    )
    assert [row["user"]["id"] for row in sorted_rows] == expected["sortedRows"]


def test_diagnostics_and_patch_modules_match_js_contract():
    expected = FIXTURES["diagnosticsPatch"]
    ranklist = make_ranklist(
        problems=[{"alias": "A", "statistics": {"accepted": 2, "submitted": 4}}],
        rows=[
            make_row(
                "u1",
                {"value": 1, "time": [70, "min"]},
                [
                    {
                        "result": "AC",
                        "time": [30, "min"],
                        "tries": 3,
                        "solutions": [
                            {"result": "WA", "time": [10, "min"]},
                            {"result": "CE", "time": [20, "min"]},
                            {"result": "AC", "time": [30, "min"]},
                        ],
                    }
                ],
            ),
            make_row(
                "u2",
                {"value": 1, "time": [40, "min"]},
                [
                    {
                        "result": "FB",
                        "time": [40, "min"],
                        "tries": 1,
                        "solutions": [{"result": "FB", "time": [40, "min"]}],
                    }
                ],
            ),
        ],
    )

    diagnostics = diagnose_ranklist(ranklist)

    assert diagnostics["issues"][0]["section"]
    assert [issue["code"] for issue in diagnostics["issues"]] == expected["issueCodes"]
    assert diagnostics["suggestions"]["firstBlood"] == expected["firstBloodSuggestions"]
    assert diagnostics["suggestions"]["problemStatistics"] == expected["problemStatisticsSuggestions"]
    assert diagnostics["suggestions"]["sorter"][0]["config"] == expected["firstSorterSuggestionConfig"]

    patch = create_ranklist_patch_from_diagnostics(ranklist, diagnostics)
    patched = patch_ranklist(ranklist, patch)

    assert patch == expected["generatedPatch"]
    assert any(operation["target"]["type"] == "sorter" for operation in patch["operations"])
    assert not any(operation["target"]["type"] == "sorterConfig" for operation in patch["operations"])
    assert patched["rows"][0]["statuses"][0]["result"] == expected["patched"]["firstRowStatusResult"]
    assert (
        patched["rows"][0]["statuses"][0]["solutions"][2]["result"]
        == expected["patched"]["firstRowAcceptedSolutionResult"]
    )
    assert patched["rows"][1]["statuses"][0]["result"] == expected["patched"]["secondRowStatusResult"]
    assert (
        patched["rows"][1]["statuses"][0]["solutions"][0]["result"]
        == expected["patched"]["secondRowAcceptedSolutionResult"]
    )
    assert patched["problems"][0]["statistics"] == expected["patched"]["problemStatistics"]
    assert patched["sorter"]["config"]["noPenaltyResults"] == expected["patched"]["noPenaltyResults"]
    assert "teamMembers" not in ranklist["rows"][0]["user"]


def test_patch_ranklist_supports_srk_targets_conditions_and_dotted_paths():
    ranklist = make_ranklist(rows=[make_row("u1"), make_row("u2")])
    patch = {
        "type": "srk-patch",
        "version": 1,
        "operations": [
            {"op": "set", "target": {"type": "contest", "path": "banner"}, "value": "https://example.com/banner.png"},
            {
                "op": "merge",
                "target": {"type": "problem", "problemIndex": 0, "problemAlias": "A", "path": "style"},
                "value": {"backgroundColor": "#ff0000"},
            },
            {
                "op": "append",
                "target": {"type": "row", "userId": "u1", "path": "user.teamMembers"},
                "value": {"name": "Coach", "role": "coach"},
                "uniqueBy": "role",
            },
            {
                "op": "set",
                "target": {"type": "sorter", "path": "config.noPenaltyResults"},
                "value": ["FB", "AC", "?", None],
            },
        ],
    }

    patched = patch_ranklist(ranklist, patch)

    assert patched["contest"]["banner"] == "https://example.com/banner.png"
    assert patched["problems"][0]["style"] == {"backgroundColor": "#ff0000"}
    assert patched["rows"][0]["user"]["teamMembers"] == [{"name": "Coach", "role": "coach"}]
    assert patched["sorter"]["config"]["noPenaltyResults"] == ["FB", "AC", "?", None]
    assert "banner" not in ranklist["contest"]


def test_ranklist_regeneration_matches_js_contract():
    expected = FIXTURES["ranklist"]
    original = make_ranklist(
        rows=[
            make_row("u1"),
            make_row("u2"),
            make_row("u3", {"value": 0, "time": [0, "ms"]}, user={"official": False}),
        ],
        problems=[{"alias": "A", "statistics": {"accepted": 0, "submitted": 0}}, {"alias": "B"}],
    )
    solutions = [
        ["u1", 0, "WA", [10, "min"]],
        ["u1", 0, "CE", [15, "min"]],
        ["u3", 0, "AC", [20, "min"]],
        ["u2", 0, "AC", [30, "min"]],
        ["u1", 0, "AC", [50, "min"]],
        ["u2", 1, "WA", [100, "min"]],
        ["u1", 1, "AC", [120, "min"]],
    ]
    assert regenerate_ranklist_by_solutions(original, solutions) == expected["regenerated"]

    default_no_penalty = make_ranklist(
        problems=[{"alias": "A"}],
        rows=[make_row("u1", {"value": 0, "time": [0, "ms"]}, [{"result": None, "solutions": []}])],
    )
    assert (
        regenerate_ranklist_by_solutions(
            default_no_penalty,
            [
                ["u1", 0, "WA", [10, "min"]],
                ["u1", 0, "CE", [15, "min"]],
                ["u1", 0, "WA", [20, "min"]],
                ["u1", 0, "?", [25, "min"]],
                ["u1", 0, "AC", [30, "min"]],
            ],
        )
        == expected["defaultNoPenalty"]
    )

    unknown_no_ac = make_ranklist(
        problems=[{"alias": "A"}],
        rows=[make_row("u1", {"value": 0, "time": [0, "ms"]}, [{"result": None, "solutions": []}])],
    )
    assert (
        regenerate_ranklist_by_solutions(
            unknown_no_ac,
            [
                ["u1", 0, "WA", [1, "min"]],
                ["u1", 0, "CE", [2, "min"]],
                ["u1", 0, "NOUT", [3, "min"]],
                ["u1", 0, "UKE", [4, "min"]],
                ["u1", 0, "WA", [5, "min"]],
                ["u1", 0, "?", [6, "min"]],
                ["u1", 0, "?", [7, "min"]],
                ["u1", 0, "?", [8, "min"]],
            ],
        )
        == expected["unknownNoAc"]
    )

    custom_no_penalty = make_ranklist(
        problems=[{"alias": "A"}],
        rows=[make_row("u1", {"value": 0, "time": [0, "ms"]}, [{"result": None, "solutions": []}])],
        sorter={"algorithm": "ICPC", "config": {"noPenaltyResults": ["FB", "AC", "?", "NOUT", "UKE", None]}},
    )
    assert (
        regenerate_ranklist_by_solutions(
            custom_no_penalty, [["u1", 0, "CE", [10, "min"]], ["u1", 0, "AC", [30, "min"]]]
        )
        == expected["customNoPenalty"]
    )

    post_ac = make_ranklist(
        problems=[{"alias": "A"}],
        rows=[make_row("u1", {"value": 0, "time": [0, "ms"]}, [{"result": None, "solutions": []}])],
    )
    assert (
        regenerate_ranklist_by_solutions(
            post_ac,
            [
                ["u1", 0, "WA", [10, "min"]],
                ["u1", 0, "AC", [20, "min"]],
                ["u1", 0, "WA", [30, "min"]],
                ["u1", 0, "FB", [40, "min"]],
            ],
        )
        == expected["postAc"]
    )


def test_ranklist_precision_incremental_and_static_match_js_contract():
    expected = FIXTURES["ranklist"]

    assert (
        regenerate_ranklist_by_solutions(
            make_ranklist(
                problems=[{"alias": "A"}],
                rows=[make_row("u1", {"value": 0, "time": [0, "ms"]}, [{"result": None, "solutions": []}])],
                sorter={"algorithm": "ICPC", "config": {"timePrecision": "min", "timeRounding": "ceil"}},
            ),
            [["u1", 0, "AC", [125, "s"]]],
        )
        == expected["timePrecision"]
    )

    ranking_precision = regenerate_ranklist_by_solutions(
        make_ranklist(
            problems=[{"alias": "A"}],
            rows=[
                make_row("slow-original-first", {"value": 0, "time": [0, "ms"]}, [{"result": None, "solutions": []}]),
                make_row("fast-original-second", {"value": 0, "time": [0, "ms"]}, [{"result": None, "solutions": []}]),
            ],
            sorter={"algorithm": "ICPC", "config": {"rankingTimePrecision": "h", "rankingTimeRounding": "floor"}},
        ),
        [["slow-original-first", 0, "AC", [359, "min"]], ["fast-original-second", 0, "AC", [301, "min"]]],
    )
    assert [row["user"]["id"] for row in ranking_precision["rows"]] == expected["rankingPrecisionOrder"]

    incremental = make_ranklist(
        problems=[{"alias": "A"}],
        rows=[
            make_row("u1", {"value": 0, "time": [0, "ms"]}, [{"result": None, "solutions": []}]),
            make_row("u2", {"value": 0, "time": [0, "ms"]}, [{"result": None, "solutions": []}]),
        ],
    )
    assert (
        regenerate_rows_by_incremental_solutions(
            incremental,
            [
                ["u1", 0, "WA", [10, "min"]],
                ["u1", 0, "CE", [15, "min"]],
                ["u2", 0, "AC", [20, "min"]],
                ["u1", 0, "AC", [35, "min"]],
            ],
        )
        == expected["incrementalRows"]
    )

    incremental_post_ac = make_ranklist(
        problems=[{"alias": "A"}],
        rows=[
            make_row(
                "u1",
                {"value": 1, "time": [20, "min"]},
                [
                    {
                        "result": "AC",
                        "time": [20, "min"],
                        "tries": 1,
                        "solutions": [{"result": "AC", "time": [20, "min"]}],
                    }
                ],
            )
        ],
    )
    assert (
        regenerate_rows_by_incremental_solutions(
            incremental_post_ac,
            [["u1", 0, "WA", [30, "min"]], ["u1", 0, "AC", [40, "min"]]],
        )
        == expected["incrementalPostAcRows"]
    )

    static_ranklist = make_ranklist(
        series=[
            {"title": "Overall", "rule": {"preset": "Normal"}},
            {"title": "Official", "rule": {"preset": "Normal", "options": {"includeOfficialOnly": True}}},
            {"title": "School", "rule": {"preset": "UniqByUserField", "options": {"field": "organization"}}},
            {
                "title": "Medals",
                "segments": [{"title": "Gold"}, {"title": "Silver"}],
                "rule": {"preset": "ICPC", "options": {"count": {"value": [1, 1], "noTied": True}}},
            },
        ],
        rows=[
            make_row("u1", {"value": 2, "time": [100, "min"]}, user={"organization": "School A"}),
            make_row("u2", {"value": 2, "time": [100, "min"]}, user={"organization": "School A"}),
            make_row("u3", {"value": 1, "time": [50, "min"]}, user={"organization": "School B", "official": False}),
            make_row("u4", {"value": 1, "time": [60, "min"]}, user={"organization": "School B"}),
        ],
    )
    assert [row["rankValues"] for row in convert_to_static_ranklist(static_ranklist)["rows"]] == expected[
        "staticRankValues"
    ]

    marker_ranklist = make_ranklist(
        series=[
            {
                "title": "Girls",
                "segments": [{"title": "Gold"}, {"title": "Silver"}],
                "rule": {"preset": "ICPC", "options": {"filter": {"byMarker": "girls"}, "count": {"value": [1, 1]}}},
            }
        ],
        rows=[
            make_row("modern-marker", {"value": 3, "time": [10, "min"]}, user={"markers": ["girls"]}),
            make_row(
                "empty-modern-marker",
                {"value": 2, "time": [20, "min"]},
                user={"marker": "girls", "markers": []},
            ),
            make_row("legacy-marker", {"value": 1, "time": [30, "min"]}, user={"marker": "girls"}),
        ],
    )
    assert [row["rankValues"][0] for row in convert_to_static_ranklist(marker_ranklist)["rows"]] == expected[
        "markerRankValues"
    ]

    invalid_filter = make_ranklist(
        series=[
            {
                "title": "Invalid filter",
                "segments": [{"title": "Gold"}],
                "rule": {
                    "preset": "ICPC",
                    "options": {
                        "filter": {"byUserFields": [{"field": "organization", "rule": "("}]},
                        "count": {"value": [1]},
                    },
                },
            }
        ],
        rows=[make_row("u1", {"value": 1, "time": [10, "min"]}, user={"organization": "SDUT"})],
    )
    assert convert_to_static_ranklist(invalid_filter)["rows"][0]["rankValues"][0] == expected["invalidFilterRankValue"]

    ratio_ranklist = make_ranklist(
        series=[
            {
                "title": "Ratio",
                "segments": [{"title": "A"}, {"title": "B"}],
                "rule": {"preset": "ICPC", "options": {"ratio": {"value": [0.1, 0.2], "rounding": "ceil"}}},
            }
        ],
        rows=[make_row(f"ratio-u{index + 1}", {"value": 10 - index, "time": [index, "min"]}) for index in range(10)],
    )
    assert [row["rankValues"][0] for row in convert_to_static_ranklist(ratio_ranklist)["rows"]] == expected[
        "ratioRankValues"
    ]

    strict_id_ranklist = make_ranklist(
        series=[
            {
                "title": "Strict ID",
                "segments": [{"title": "Only"}],
                "rule": {"preset": "ICPC", "options": {"filter": {"byMarker": "girls"}, "count": {"value": [2]}}},
            }
        ],
        rows=[
            make_row(
                "fallback-a", {"value": 2, "time": [10, "min"]}, user={"id": None, "name": "No ID A", "marker": "girls"}
            ),
            make_row("fallback-b", {"value": 1, "time": [20, "min"]}, user={"id": None, "name": "No ID B"}),
        ],
    )
    assert [row["rankValues"][0] for row in convert_to_static_ranklist(strict_id_ranklist)["rows"]] == expected[
        "strictIdRankValues"
    ]


@pytest.mark.parametrize("case", FIXTURES["srk040"])
def test_srk040_ranks_match_js(case):
    ranklist = case["input"].copy()
    options = _ranklist_sort_options(ranklist)
    ranklist["rows"] = sort_rows(list(ranklist["rows"]), options)
    rows = convert_to_static_ranklist(ranklist)["rows"]
    assert [{"id": row["user"]["id"], "rankValues": row["rankValues"]} for row in rows] == case["expected"]


def test_signed_durations():
    assert parse_time_duration("-0:00:00.000000001") == (-1, "ns")
    assert parse_time_duration("0:00:01.1234") == (1123400, "us")
    assert format_time_duration("0:00:01.123456789", "ns") == 1123456789
    assert format_time_duration([1.001, "s"], "ms") == 1001
    assert format_time_duration([1, "m"], "min") == 1
    assert format_time_duration([-1, "us"], "ns") == -1000
    for bad in ("0:60:00", "1:00:60", "1:00:00.0000000000", "1:02", "0:00:00.", "+0:00:00", ["1", "s"], [1, "ms", 2]):
        with pytest.raises(ValueError):
            parse_time_duration(bad)


def test_srk040_scoring_and_diagnostics():
    config = {"penalty": "0:00:00.000000001"}
    ranklist = make_ranklist(
        version="0.4.0",
        sorter={"algorithm": "ICPC", "config": config},
        rows=[make_row("late"), make_row("early")],
    )
    timeline = [
        ["early", 0, "WA", [-1, "us"]],
        ["early", 0, "AC", [2, "ns"]],
        ["late", 0, "AC", "0:00:00.000000003"],
        ["early", 0, "AC", [5, "s"]],
        ["early", 1, "?", [10, "s"]],
        ["late", 1, "?", [11, "s"]],
    ]
    full = regenerate_ranklist_by_solutions(ranklist, timeline)
    assert full["rows"] == regenerate_rows_by_incremental_solutions(ranklist, timeline)
    assert full["rows"][0]["user"]["id"] == "early"
    assert full["rows"][0]["score"]["time"] == [0.000003, "ms"]
    del full["rows"][0]["statuses"][0]["solutions"]
    updated = regenerate_rows_by_incremental_solutions(full, [["early", 0, "AC", "0:00:10"]])
    assert updated[0]["user"]["id"] == "early"
    full["rows"].reverse()
    report = diagnose_ranklist(full)
    assert report["summary"]["precision"]["solutionTime"]["actualUnit"] == "ns"
    assert report["correctness"]["checks"]["rowOrder"]["status"] == "fail"
    config["rankingTimePrecision"] = "ms"
    tied = regenerate_ranklist_by_solutions(ranklist, timeline)
    assert [row["user"]["id"] for row in tied["rows"]] == ["late", "early"]
    assert [row["rankValues"][0]["rank"] for row in convert_to_static_ranklist(tied)["rows"]] == [1, 1]
    assert diagnose_ranklist(tied)["correctness"]["checks"]["rowOrder"]["status"] == "pass"
    config.update(timePrecision="ms", timeRounding="ceil")
    rounded = regenerate_ranklist_by_solutions(ranklist, timeline)
    assert [row["score"]["time"] for row in rounded["rows"]] == [[1, "ms"], [1.000001, "ms"]]
    assert [row["rankValues"][0]["rank"] for row in convert_to_static_ranklist(rounded)["rows"]] == [1, 1]


@pytest.mark.parametrize(
    "config, order, ranks",
    [
        ({"rankingTimeRounding": "ceil"}, ["exact", "early", "late"], [1, 2, 3]),
        ({"rankingTimePrecision": "min"}, ["late", "early", "exact"], [1, 1, 1]),
        ({"rankingTimePrecision": "m", "rankingTimeRounding": "ceil"}, ["exact", "late", "early"], [1, 2, 2]),
        ({"rankingTimePrecision": "min", "rankingTimeRounding": "round"}, ["early", "exact", "late"], [1, 1, 3]),
    ],
)
def test_ranking_precision_on_effective_acceptance(config, order, ranks):
    # All three displayed penalties are 92 minutes. Only the unrounded acceptance times differ.
    users = ["late", "early", "exact"]
    source = make_ranklist(
        version="0.4.0",
        sorter={"algorithm": "ICPC", "config": {"timePrecision": "min", **config}},
        rows=[make_row(uid, user={"markers": ["x"]}) for uid in users],
        series=[
            {"rule": {"preset": "Normal"}},
            {"rule": {"preset": "ICPC", "options": {"filter": {"byMarker": "x"}}}},
        ],
    )
    timeline = [
        ["exact", 0, "FB", [92, "min"]],
        ["early", 0, "AC", "1:32:09"],
        ["late", 0, "AC", [5550, "s"]],
        ["early", 0, "AC", [95, "min"]],
        ["exact", 1, "?", [99, "min"]],
    ]
    full = regenerate_ranklist_by_solutions(source, timeline)
    assert full["rows"] == regenerate_rows_by_incremental_solutions(source, timeline)
    assert [row["user"]["id"] for row in full["rows"]] == order
    assert all(row["score"] == {"value": 1, "time": [5520000, "ms"]} for row in full["rows"])
    static = convert_to_static_ranklist(full)
    assert [[v["rank"] for v in row["rankValues"]] for row in static["rows"]] == [[rank, rank] for rank in ranks]
    full["rows"].reverse()
    status = diagnose_ranklist(full)["correctness"]["checks"]["rowOrder"]["status"]
    assert status == ("pass" if ranks == [1, 1, 1] else "fail")

    legacy = regenerate_ranklist_by_solutions({**source, "version": "0.3.14"}, timeline)
    assert [row["user"]["id"] for row in legacy["rows"]] == users
    assert [row["rankValues"][1]["rank"] for row in convert_to_static_ranklist(legacy)["rows"]] == [1, 1, 1]


def test_round_preserves_safe_integer_nanoseconds():
    options = {"sortCriteria": ["lastAccepted.asc"], "rankingTimePrecision": "ns", "rankingTimeRounding": "round"}
    rows = [
        make_row("late", statuses=[{"result": "AC", "time": [2**52 + 2, "ns"]}]),
        make_row("early", statuses=[{"result": "AC", "time": [2**52 + 1, "ns"]}]),
    ]
    assert [row["user"]["id"] for row in sort_rows(rows, options)] == ["early", "late"]


def test_duration_boundaries_and_rounding():
    assert parse_time_duration("0:00:00.1") == (100, "ms")
    assert parse_time_duration("-0:00:00.000000000") == (0, "ns")
    assert format_time_duration("0:00:01.000000001", "ns") == 1_000_000_001
    assert format_time_duration([1.000000001, "s"], "ns") == 1_000_000_001
    assert format_time_duration([0.000000001, "s"], "ns") == 1
    for bad in ("9" * 400 + ":00:00", [10**400, "s"], [True, "ms"], [1, ["min"]]):
        with pytest.raises(ValueError):
            parse_time_duration(bad)
    source = make_ranklist(
        version="0.4.0",
        sorter={"algorithm": "ICPC", "config": {"timePrecision": "ms", "timeRounding": "round"}},
        rows=[make_row("x"), make_row("y")],
    )
    timeline = [["x", 0, "AC", "-0:00:00.001500001"], ["y", 0, "FB", [-1500, "us"]]]
    full = regenerate_ranklist_by_solutions(source, timeline)
    assert full["rows"] == regenerate_rows_by_incremental_solutions(source, timeline)
    assert [row["score"]["time"] for row in full["rows"]] == [[-2, "ms"], [-1, "ms"]]


def test_replay_version_and_sorter():
    for version in ("0.3.0", "0.4.0", "0.4.0-rc.1", "0.4.0+build.42"):
        assert can_regenerate_ranklist(make_ranklist(version=version))
    for version in ("0.2.9", "0.3.0-rc.1", "invalid", "0.4.0-01", None, 123):
        assert not can_regenerate_ranklist(make_ranklist(version=version))
    source = make_ranklist(
        version="0.4.0",
        sorter={"algorithm": "score"},
        rows=[make_row("x", {"value": 1, "time": [2, "s"]}), make_row("y", {"value": 1, "time": [1, "s"]})],
    )
    assert not can_regenerate_ranklist(source)
    assert not can_regenerate_ranklist(make_ranklist(sorter=None))
    assert [row["rankValues"][0]["rank"] for row in convert_to_static_ranklist(source)["rows"]] == [1, 1]
    for version, expected in (("0.4.0-rc.1", [1, 1]), ("0.4.0+build.42", [1, 2])):
        source["rows"] = [
            make_row(uid, {"value": 1, "time": [1, "min"]}, [{"result": "AC", "time": [time, "s"]}])
            for uid, time in (("x", 60), ("y", 61))
        ]
        source.update(version=version, sorter={"algorithm": "ICPC"})
        assert [row["rankValues"][0]["rank"] for row in convert_to_static_ranklist(source)["rows"]] == expected


def test_score_sort_criteria():
    config = {"sortCriteria": ["scoreValue.desc", "scoreTime.asc"]}
    source = make_ranklist(
        version="0.4.1",
        sorter={"algorithm": "score", "config": config},
        rows=[
            make_row("late", {"value": 140, "time": [62, "s"]}),
            make_row("early", {"value": 140, "time": "0:01:01"}, [{"result": "AC", "time": [60, "s"]}]),
            make_row("same", {"value": 140, "time": [61, "s"]}),
            make_row("lower", {"value": 100, "time": [1, "s"]}),
        ],
    )
    sort_rows(source["rows"], _ranklist_sort_options(source))
    rows = convert_to_static_ranklist(source)["rows"]
    assert [row["user"]["id"] for row in rows] == ["early", "same", "late", "lower"]
    assert [row["rankValues"][0]["rank"] for row in rows] == [1, 1, 3, 4]
    for fallback in ({}, {"sortCriteria": []}, {"sortCriteria": ["lastAccepted.asc"]}):
        source["sorter"]["config"] = fallback
        rows = convert_to_static_ranklist(source)["rows"]
        assert [row["rankValues"][0]["rank"] for row in rows] == [1, 1, 1, 4]


def test_timeline_replay_and_inclusive_filter():
    rows = [
        make_row(
            "a",
            statuses=[
                {"result": "AC", "tries": 2, "time": "0:00:00.1"},
                {"result": "?", "solutions": [{"result": "?", "time": [100, "ms"]}]},
            ],
        ),
        make_row(
            "b",
            statuses=[
                {
                    "result": "FB",
                    "solutions": [
                        {"result": "WA", "time": "-0:00:00.000000001"},
                        {"result": "CE", "time": [0, "ns"]},
                        {"result": "FB", "time": [0.1, "s"]},
                        {"result": "AC", "time": "0:00:00.100000001"},
                    ],
                },
                {"result": "AC"},
            ],
        ),
    ]
    before = copy.deepcopy(rows)
    timeline = get_sorted_calculated_raw_solutions(rows)
    assert [entry[2] for entry in timeline] == ["WA", "CE", "RJ", "FB", "AC", "?", "AC"]
    assert filter_solutions_until(timeline, [-2, "ns"]) == []
    assert filter_solutions_until(timeline, [0, "ns"]) == timeline[:2]
    assert filter_solutions_until(timeline, "0:00:00.100") == timeline[:-1]
    assert filter_solutions_until(timeline, [100000001, "ns"]) == timeline
    assert rows == before
    full = regenerate_ranklist_by_solutions(make_ranklist(version="0.4.0", rows=rows), timeline)
    assert calculate_problem_statistics(full) == [{"accepted": 2, "submitted": 4}, {"accepted": 0, "submitted": 1}]
    assert get_sorted_calculated_raw_solutions(full["rows"]) == timeline


@pytest.mark.parametrize("config, tries", [({}, 2), ({"noPenaltyResults": []}, 3)])
def test_frozen_before_solve(config, tries):
    source = make_ranklist(version="0.4.0", rows=[make_row("x")], sorter={"algorithm": "ICPC", "config": config})
    timeline = [
        ["x", 0, "WA", [1, "s"]],
        ["x", 0, "?", [2, "s"]],
        ["x", 1, "?", [3, "s"]],
        ["x", 0, "FB", "0:00:04"],
    ]
    partial = regenerate_ranklist_by_solutions(source, timeline[:-1])
    full = regenerate_ranklist_by_solutions(source, timeline)
    assert full["rows"] == regenerate_rows_by_incremental_solutions(partial, timeline[-1:])
    assert full["rows"][0]["score"]["time"] == [(4 + 1200 * (tries - 1)) * 1000, "ms"]
    assert [status["tries"] for status in full["rows"][0]["statuses"]] == [tries, 1]
    assert [problem["statistics"]["submitted"] for problem in full["problems"]] == [tries, 1]
    checks = diagnose_ranklist(full)["correctness"]["checks"]
    for key in ("scores", "statusSummaries", "problemStatistics"):
        assert checks[key]["status"] == "pass"


def test_duplicate_after_incomplete_history():
    status = {"result": "FB", "tries": 2, "solutions": [{"result": "WA", "time": [1, "s"]}]}
    source = make_ranklist(version="0.4.0", rows=[make_row("x", statuses=[status])])
    duplicate = [["x", 0, "AC", "0:00:59"]]
    assert regenerate_rows_by_incremental_solutions(source, duplicate) == source["rows"]
    status["time"] = [2, "s"]
    updated = regenerate_rows_by_incremental_solutions(source, duplicate)
    assert updated[0]["statuses"][0]["solutions"] == [
        {"result": "WA", "time": [1, "s"]},
        {"result": "FB", "time": [2, "s"]},
        {"result": "AC", "time": "0:00:59"},
    ]
    assert len(status["solutions"]) == 1


def test_nanosecond_diagnostics_and_first_blood_patch():
    source = make_ranklist(version="0.4.0", rows=[make_row("x"), make_row("y")])
    for accepted, expected in (("0:00:59.999999999", "warning"), ("0:01:00.000000001", "pass")):
        board = regenerate_ranklist_by_solutions(source, [["x", 0, "FB", accepted]])
        board["rows"][0]["statuses"][0]["time"] = [1, "min"]
        assert diagnose_ranklist(board)["correctness"]["checks"]["statusSummaries"]["status"] == expected
    timeline = [["x", 0, "AC", "0:00:01.000000001"], ["y", 0, "FB", [1000000002, "ns"]]]
    board = regenerate_ranklist_by_solutions(source, timeline)
    report = diagnose_ranklist(board)
    report["suggestions"]["firstBlood"][0]["time"] = [1000000001, "ns"]
    patched = patch_ranklist(board, create_ranklist_patch_from_diagnostics(board, report))
    assert [row["statuses"][0]["solutions"][0]["result"] for row in patched["rows"]] == ["FB", "AC"]
    assert board["rows"][0]["statuses"][0]["result"] == "AC"


def test_replay_of_frozen_summary_excluding_unknown_tries():
    source = make_ranklist(version="0.4.0", rows=[make_row("x")])
    prefix = [["x", 0, "WA", [1, "s"]], ["x", 0, "?", [2, "s"]]]
    partial = regenerate_ranklist_by_solutions(source, prefix)
    partial["rows"][0]["statuses"][0]["tries"] = 1
    partial["problems"][0]["statistics"]["submitted"] = 1
    checks = diagnose_ranklist(partial)["correctness"]["checks"]
    for key in ("statusSummaries", "problemStatistics"):
        assert checks[key]["status"] == "pass"
    accepted = [["x", 0, "FB", [3, "s"]]]
    assert regenerate_rows_by_incremental_solutions(partial, accepted) == regenerate_ranklist_by_solutions(
        source, prefix + accepted
    )["rows"]
