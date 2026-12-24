package srkutils

import (
	"encoding/json"
	"strings"
	"testing"
)

func TestSRK040RanksMatchJS(t *testing.T) {
	cases := asSlice(loadFixtures(t)["srk040"])
	if len(cases) == 0 {
		t.Fatal("missing SRK 0.4.0 fixtures")
	}
	for _, raw := range cases {
		testCase := asMap(raw)
		input := asMap(testCase["input"])
		rows := []map[string]any{}
		for _, row := range asSlice(input["rows"]) {
			rows = append(rows, asMap(row))
		}
		input["rows"] = SortRows(rows, ranklistSortOptions(input))
		got := []map[string]any{}
		for _, item := range asSlice(ConvertToStaticRanklist(input)["rows"]) {
			row := asMap(item)
			got = append(got, map[string]any{"id": asMap(row["user"])["id"], "rankValues": row["rankValues"]})
		}
		assertJSONEqual(t, got, testCase["expected"])
	}
}

func TestSignedDurations(t *testing.T) {
	var parsed TimeDuration
	if err := json.Unmarshal([]byte("\"-0:00:00.000000001\""), &parsed); err != nil || parsed.Value != -1 || parsed.Unit != TimeUnitNanoseconds {
		t.Fatalf("parse failed: %+v, %v", parsed, err)
	}
	for _, bad := range []any{"0:60:00", "1:00:60", "1:00:00.0000000000", "1:02", "0:00:00.", "+0:00:00", array("1", "s"), array(1, "ms", 2)} {
		if _, err := ParseTimeDuration(bad); err == nil {
			t.Fatalf("invalid duration accepted: %v", bad)
		}
	}
	assertJSONEqual(t, FormatTimeDuration("0:00:01.123456789", "ns", nil), 1123456789)
	assertJSONEqual(t, FormatTimeDuration(array(1.001, "s"), "ms", nil), 1001)
	assertJSONEqual(t, FormatTimeDuration(array(1, "m"), "min", nil), 1)
	assertJSONEqual(t, FormatTimeDuration(array(-1, "us"), "ns", nil), -1000)
}

func TestSRK040ScoringAndDiagnostics(t *testing.T) {
	config := map[string]any{"penalty": "0:00:00.000000001"}
	input := makeRanklist(map[string]any{
		"version": "0.4.0",
		"sorter":  map[string]any{"algorithm": "ICPC", "config": config},
		"rows":    array(makeRow("late", nil, nil, nil), makeRow("early", nil, nil, nil)),
	})
	timeline := [][]any{
		array("early", 0, "WA", array(-1, "us")),
		array("early", 0, "AC", array(2, "ns")),
		array("late", 0, "AC", "0:00:00.000000003"),
		array("early", 0, "AC", array(5, "s")),
		array("early", 1, "?", array(10, "s")),
		array("late", 1, "?", array(11, "s")),
	}
	full := RegenerateRanklistBySolutions(input, timeline)
	rows := full["rows"].([]map[string]any)
	assertJSONEqual(t, rows, RegenerateRowsByIncrementalSolutions(input, timeline))
	assertJSONEqual(t, asMap(rows[0]["user"])["id"], "early")
	assertJSONEqual(t, asMap(rows[0]["score"])["time"], array(0.000003, "ms"))
	delete(asMap(asSlice(rows[0]["statuses"])[0]), "solutions")
	updated := RegenerateRowsByIncrementalSolutions(full, [][]any{array("early", 0, "AC", "0:00:10")})
	assertJSONEqual(t, asMap(updated[0]["user"])["id"], "early")
	rows[0], rows[1] = rows[1], rows[0]
	report := DiagnoseRanklist(full, nil)
	assertJSONEqual(t, asMap(asMap(report.Summary["precision"])["solutionTime"])["actualUnit"], "ns")
	assertJSONEqual(t, asMap(asMap(report.Correctness["checks"])["rowOrder"])["status"], "fail")
	config["rankingTimePrecision"] = "ms"
	tied := RegenerateRanklistBySolutions(input, timeline)
	assertJSONEqual(t, asMap(asMap(asSlice(tied["rows"])[0])["user"])["id"], "late")
	for _, row := range asSlice(ConvertToStaticRanklist(tied)["rows"]) {
		assertJSONEqual(t, asMap(asSlice(asMap(row)["rankValues"])[0])["rank"], 1)
	}
	report = DiagnoseRanklist(tied, nil)
	assertJSONEqual(t, asMap(asMap(report.Correctness["checks"])["rowOrder"])["status"], "pass")
	config["timePrecision"] = "ms"
	config["timeRounding"] = "ceil"
	rounded := RegenerateRanklistBySolutions(input, timeline)
	for i, row := range asSlice(ConvertToStaticRanklist(rounded)["rows"]) {
		assertJSONEqual(t, asMap(asMap(row)["score"])["time"], array([]float64{1, 1.000001}[i], "ms"))
		assertJSONEqual(t, asMap(asSlice(asMap(row)["rankValues"])[0])["rank"], 1)
	}
}

func TestRankingPrecisionOnEffectiveAcceptance(t *testing.T) {
	// All three displayed penalties are 92 minutes. Only the unrounded acceptance times differ.
	timeline := [][]any{
		array("exact", 0, "FB", array(92, "min")),
		array("early", 0, "AC", "1:32:09"),
		array("late", 0, "AC", array(5550, "s")),
		array("early", 0, "AC", array(95, "min")),
		array("exact", 1, "?", array(99, "min")),
	}
	for _, tc := range []struct {
		name    string
		options map[string]any
		order   []string
		ranks   []int
	}{
		{"raw", map[string]any{"rankingTimeRounding": "ceil"}, []string{"exact", "early", "late"}, []int{1, 2, 3}},
		{"floor", map[string]any{"rankingTimePrecision": "min"}, []string{"late", "early", "exact"}, []int{1, 1, 1}},
		{"ceil", map[string]any{"rankingTimePrecision": "m", "rankingTimeRounding": "ceil"}, []string{"exact", "late", "early"}, []int{1, 2, 2}},
		{"round", map[string]any{"rankingTimePrecision": "min", "rankingTimeRounding": "round"}, []string{"early", "exact", "late"}, []int{1, 1, 3}},
	} {
		t.Run(tc.name, func(t *testing.T) {
			users := []string{"late", "early", "exact"}
			initial := []map[string]any{}
			for _, id := range users {
				statuses := array(
					map[string]any{"result": nil, "solutions": []any{}},
					map[string]any{"result": nil, "solutions": []any{}},
				)
				initial = append(initial, makeRow(id, nil, statuses, map[string]any{"markers": array("x")}))
			}
			tc.options["timePrecision"] = "min"
			input := makeRanklist(map[string]any{
				"version": "0.4.0",
				"sorter":  map[string]any{"algorithm": "ICPC", "config": tc.options},
				"rows":    initial,
				"series": array(
					map[string]any{"rule": map[string]any{"preset": "Normal"}},
					map[string]any{"rule": map[string]any{"preset": "ICPC", "options": map[string]any{"filter": map[string]any{"byMarker": "x"}}}},
				),
			})
			full := RegenerateRanklistBySolutions(input, timeline)
			rows := full["rows"].([]map[string]any)
			assertJSONEqual(t, rows, RegenerateRowsByIncrementalSolutions(input, timeline))
			for i, row := range asSlice(ConvertToStaticRanklist(full)["rows"]) {
				assertJSONEqual(t, asMap(asMap(row)["user"])["id"], tc.order[i])
				assertJSONEqual(t, asMap(row)["score"], map[string]any{"value": 1, "time": array(5520000, "ms")})
				for _, v := range asSlice(asMap(row)["rankValues"]) {
					assertJSONEqual(t, asMap(v)["rank"], tc.ranks[i])
				}
			}
			rows[0], rows[2] = rows[2], rows[0]
			report := DiagnoseRanklist(full, nil)
			want := "fail"
			if tc.ranks[2] == 1 {
				want = "pass"
			}
			assertJSONEqual(t, asMap(asMap(report.Correctness["checks"])["rowOrder"])["status"], want)

			input["version"] = "0.3.14"
			legacy := RegenerateRanklistBySolutions(input, timeline)
			for i, row := range asSlice(ConvertToStaticRanklist(legacy)["rows"]) {
				assertJSONEqual(t, asMap(asMap(row)["user"])["id"], users[i])
				assertJSONEqual(t, asMap(asSlice(asMap(row)["rankValues"])[1])["rank"], 1)
			}
		})
	}
}

func TestRoundPreservesSafeIntegerNanoseconds(t *testing.T) {
	options := map[string]any{
		"sortCriteria":         []string{"lastAccepted.asc"},
		"rankingTimePrecision": "ns",
		"rankingTimeRounding":  "round",
	}
	rows := []map[string]any{
		makeRow("late", nil, array(map[string]any{"result": "AC", "time": array(int64(1<<52)+2, "ns")}), nil),
		makeRow("early", nil, array(map[string]any{"result": "AC", "time": array(int64(1<<52)+1, "ns")}), nil),
	}
	SortRows(rows, options)
	assertJSONEqual(t, asMap(rows[0]["user"])["id"], "early")
}

func TestDurationBoundariesAndRounding(t *testing.T) {
	parsed, err := ParseTimeDuration("0:00:00.1")
	if err != nil || parsed.Value != 100 || parsed.Unit != TimeUnitMilliseconds {
		t.Fatalf("short fraction: %+v, %v", parsed, err)
	}
	assertJSONEqual(t, FormatTimeDuration("-0:00:00.000000000", "ns", nil), 0)
	assertJSONEqual(t, FormatTimeDuration("0:00:01.000000001", "ns", nil), 1000000001)
	assertJSONEqual(t, FormatTimeDuration(array(1.000000001, TimeUnitSeconds), "ns", nil), 1000000001)
	assertJSONEqual(t, FormatTimeDuration(array(0.000000001, "s"), "ns", nil), 1)
	for _, bad := range []any{strings.Repeat("9", 400) + ":00:00", array(true, "ms"), array(1, []string{"min"})} {
		if _, err := ParseTimeDuration(bad); err == nil {
			t.Fatalf("invalid duration accepted: %v", bad)
		}
	}
	config := map[string]any{"timePrecision": "ms", "timeRounding": "round"}
	source := makeRanklist(map[string]any{
		"version":  "0.4.0",
		"problems": array(map[string]any{"alias": "A"}),
		"sorter":   map[string]any{"algorithm": "ICPC", "config": config},
		"rows":     array(makeRow("x", nil, array(map[string]any{"result": nil}), nil), makeRow("y", nil, array(map[string]any{"result": nil}), nil)),
	})
	timeline := [][]any{array("x", 0, "AC", "-0:00:00.001500001"), array("y", 0, "FB", array(-1500, "us"))}
	full := RegenerateRanklistBySolutions(source, timeline)
	rows := full["rows"].([]map[string]any)
	assertJSONEqual(t, rows, RegenerateRowsByIncrementalSolutions(source, timeline))
	assertJSONEqual(t, asMap(rows[0]["score"])["time"], array(-2, "ms"))
	assertJSONEqual(t, asMap(rows[1]["score"])["time"], array(-1, "ms"))
}

func TestReplayVersionAndSorter(t *testing.T) {
	for _, version := range []string{"0.3.0", "0.4.0", "0.4.0-rc.1", "0.4.0+build.42"} {
		if !CanRegenerateRanklist(makeRanklist(map[string]any{"version": version})) {
			t.Fatalf("unexpected unsupported version %v", version)
		}
	}
	for _, version := range []any{"0.2.9", "0.3.0-rc.1", "invalid", "0.4.0-01", nil, 123} {
		if CanRegenerateRanklist(makeRanklist(map[string]any{"version": version})) {
			t.Fatalf("unexpected supported version %v", version)
		}
	}
	source := makeRanklist(map[string]any{
		"version": "0.4.0", "sorter": map[string]any{"algorithm": "score"},
		"rows": array(
			makeRow("x", map[string]any{"value": 1, "time": array(2, "s")}, nil, nil),
			makeRow("y", map[string]any{"value": 1, "time": array(1, "s")}, nil, nil),
		),
	})
	if CanRegenerateRanklist(source) || CanRegenerateRanklist(makeRanklist(map[string]any{"sorter": nil})) {
		t.Fatal("expected non-ICPC sorter to disable replay")
	}
	for _, raw := range asSlice(ConvertToStaticRanklist(source)["rows"]) {
		assertJSONEqual(t, asMap(asSlice(asMap(raw)["rankValues"])[0])["rank"], 1)
	}
	source["sorter"] = map[string]any{"algorithm": "ICPC"}
	score := map[string]any{"value": 1, "time": array(1, "min")}
	source["rows"] = array(
		makeRow("x", score, array(map[string]any{"result": "AC", "time": array(60, "s")}), nil),
		makeRow("y", score, array(map[string]any{"result": "AC", "time": array(61, "s")}), nil),
	)
	for version, rank := range map[string]int{"0.4.0-rc.1": 1, "0.4.0+build.42": 2} {
		source["version"] = version
		second := asMap(asSlice(ConvertToStaticRanklist(source)["rows"])[1])
		assertJSONEqual(t, asMap(asSlice(second["rankValues"])[0])["rank"], rank)
	}
}

func TestScoreSortCriteria(t *testing.T) {
	sorter := map[string]any{"algorithm": "score", "config": map[string]any{
		"sortCriteria": []string{"scoreValue.desc", "scoreTime.asc"},
	}}
	source := makeRanklist(map[string]any{"version": "0.4.1", "sorter": sorter})
	rows := []map[string]any{
		makeRow("late", map[string]any{"value": 140, "time": array(62, "s")}, nil, nil),
		makeRow("early", map[string]any{"value": 140, "time": "0:01:01"}, array(map[string]any{"result": "AC", "time": array(60, "s")}), nil),
		makeRow("same", map[string]any{"value": 140, "time": array(61, "s")}, nil, nil),
		makeRow("lower", map[string]any{"value": 100, "time": array(1, "s")}, nil, nil),
	}
	source["rows"] = SortRows(rows, ranklistSortOptions(source))
	ranks := func() []any {
		var got []any
		for _, raw := range asSlice(ConvertToStaticRanklist(source)["rows"]) {
			row := asMap(raw)
			got = append(got, array(asMap(row["user"])["id"], asMap(asSlice(row["rankValues"])[0])["rank"]))
		}
		return got
	}
	assertJSONEqual(t, ranks(), array(array("early", 1), array("same", 1), array("late", 3), array("lower", 4)))
	for _, config := range []map[string]any{{}, {"sortCriteria": array()}, {"sortCriteria": array("lastAccepted.asc")}} {
		sorter["config"] = config
		assertJSONEqual(t, ranks(), array(array("early", 1), array("same", 1), array("late", 1), array("lower", 4)))
	}
}

func TestTimelineReplayAndInclusiveFilter(t *testing.T) {
	rows := []map[string]any{
		makeRow("a", nil, array(
			map[string]any{"result": "AC", "tries": 2, "time": "0:00:00.1"},
			map[string]any{"result": "?", "solutions": array(map[string]any{"result": "?", "time": array(100, "ms")})},
		), nil),
		makeRow("b", nil, array(
			map[string]any{"result": "FB", "solutions": array(
				map[string]any{"result": "WA", "time": "-0:00:00.000000001"},
				map[string]any{"result": "CE", "time": array(0, "ns")},
				map[string]any{"result": "FB", "time": array(0.1, "s")},
				map[string]any{"result": "AC", "time": "0:00:00.100000001"},
			)},
			map[string]any{"result": "AC"},
		), nil),
	}
	before := deepCopyAny(rows)
	timeline := GetSortedCalculatedRawSolutions(rows)
	results := []any{}
	for _, item := range timeline {
		results = append(results, item[2])
	}
	assertJSONEqual(t, results, array("WA", "CE", "RJ", "FB", "AC", "?", "AC"))
	assertJSONEqual(t, FilterSolutionsUntil(timeline, array(-2, "ns")), [][]any{})
	assertJSONEqual(t, FilterSolutionsUntil(timeline, array(0, "ns")), timeline[:2])
	assertJSONEqual(t, FilterSolutionsUntil(timeline, "0:00:00.100"), timeline[:len(timeline)-1])
	assertJSONEqual(t, FilterSolutionsUntil(timeline, array(100000001, "ns")), timeline)
	assertJSONEqual(t, rows, before)
	full := RegenerateRanklistBySolutions(makeRanklist(map[string]any{"version": "0.4.0", "rows": rows}), timeline)
	assertJSONEqual(t, CalculateProblemStatistics(full), array(
		map[string]any{"accepted": 2, "submitted": 4}, map[string]any{"accepted": 0, "submitted": 1},
	))
	assertJSONEqual(t, GetSortedCalculatedRawSolutions(full["rows"].([]map[string]any)), timeline)
}

func TestFrozenBeforeSolve(t *testing.T) {
	for _, tc := range []struct {
		config map[string]any
		tries  int
	}{
		{map[string]any{}, 2},
		{map[string]any{"noPenaltyResults": []any{}}, 3},
	} {
		source := makeRanklist(map[string]any{
			"version": "0.4.0", "rows": array(makeRow("x", nil, nil, nil)),
			"sorter": map[string]any{"algorithm": "ICPC", "config": tc.config},
		})
		timeline := [][]any{
			array("x", 0, "WA", array(1, "s")), array("x", 0, "?", array(2, "s")),
			array("x", 1, "?", array(3, "s")), array("x", 0, "FB", "0:00:04"),
		}
		partial := RegenerateRanklistBySolutions(source, timeline[:3])
		full := RegenerateRanklistBySolutions(source, timeline)
		assertJSONEqual(t, full["rows"], RegenerateRowsByIncrementalSolutions(partial, timeline[3:]))
		row := asMap(asSlice(full["rows"])[0])
		assertJSONEqual(t, asMap(row["score"])["time"], array((4+1200*(tc.tries-1))*1000, "ms"))
		for index, tries := range []int{tc.tries, 1} {
			assertJSONEqual(t, asMap(asSlice(row["statuses"])[index])["tries"], tries)
			assertJSONEqual(t, asMap(asMap(asSlice(full["problems"])[index])["statistics"])["submitted"], tries)
		}
		checks := asMap(DiagnoseRanklist(full, nil).Correctness["checks"])
		for _, key := range []string{"scores", "statusSummaries", "problemStatistics"} {
			assertJSONEqual(t, asMap(checks[key])["status"], "pass")
		}
	}
}

func TestDuplicateAfterIncompleteHistory(t *testing.T) {
	wrong := map[string]any{"result": "WA", "time": array(1, "s")}
	status := map[string]any{"result": "FB", "tries": 2, "solutions": array(wrong)}
	source := makeRanklist(map[string]any{"version": "0.4.0", "rows": array(makeRow("x", nil, array(status), nil))})
	duplicate := [][]any{array("x", 0, "AC", "0:00:59")}
	assertJSONEqual(t, RegenerateRowsByIncrementalSolutions(source, duplicate), source["rows"])
	status["time"] = array(2, "s")
	updated := RegenerateRowsByIncrementalSolutions(source, duplicate)
	assertJSONEqual(t, asMap(asSlice(updated[0]["statuses"])[0])["solutions"], array(
		wrong, map[string]any{"result": "FB", "time": array(2, "s")}, map[string]any{"result": "AC", "time": "0:00:59"},
	))
	assertJSONEqual(t, len(asSlice(status["solutions"])), 1)
}

func TestNanosecondDiagnosticsAndFirstBloodPatch(t *testing.T) {
	source := makeRanklist(map[string]any{
		"version": "0.4.0", "rows": array(makeRow("x", nil, nil, nil), makeRow("y", nil, nil, nil)),
	})
	for accepted, expected := range map[string]string{"0:00:59.999999999": "warning", "0:01:00.000000001": "pass"} {
		board := RegenerateRanklistBySolutions(source, [][]any{array("x", 0, "FB", accepted)})
		row := asMap(asSlice(board["rows"])[0])
		asMap(asSlice(row["statuses"])[0])["time"] = array(1, "min")
		checks := asMap(DiagnoseRanklist(board, nil).Correctness["checks"])
		assertJSONEqual(t, asMap(checks["statusSummaries"])["status"], expected)
	}
	timeline := [][]any{array("x", 0, "AC", "0:00:01.000000001"), array("y", 0, "FB", array(1000000002, "ns"))}
	board := RegenerateRanklistBySolutions(source, timeline)
	report := DiagnoseRanklist(board, nil)
	asMap(asSlice(report.Suggestions["firstBlood"])[0])["time"] = array(1000000001, "ns")
	patched := PatchRanklist(board, CreateRanklistPatchFromDiagnostics(board, report, nil), nil)
	for i, expected := range []string{"FB", "AC"} {
		status := asMap(asSlice(asMap(asSlice(patched["rows"])[i])["statuses"])[0])
		assertJSONEqual(t, asMap(asSlice(status["solutions"])[0])["result"], expected)
	}
	assertJSONEqual(t, asMap(asSlice(asMap(asSlice(board["rows"])[0])["statuses"])[0])["result"], "AC")
}

func TestReplayOfFrozenSummaryExcludingUnknownTries(t *testing.T) {
	source := makeRanklist(map[string]any{"version": "0.4.0", "rows": array(makeRow("x", nil, nil, nil))})
	prefix := [][]any{array("x", 0, "WA", array(1, "s")), array("x", 0, "?", array(2, "s"))}
	partial := RegenerateRanklistBySolutions(source, prefix)
	asMap(asSlice(asMap(asSlice(partial["rows"])[0])["statuses"])[0])["tries"] = 1
	asMap(asMap(asSlice(partial["problems"])[0])["statistics"])["submitted"] = 1
	checks := asMap(DiagnoseRanklist(partial, nil).Correctness["checks"])
	for _, key := range []string{"statusSummaries", "problemStatistics"} {
		assertJSONEqual(t, asMap(checks[key])["status"], "pass")
	}
	accepted := [][]any{array("x", 0, "FB", array(3, "s"))}
	assertJSONEqual(t, RegenerateRowsByIncrementalSolutions(partial, accepted), RegenerateRanklistBySolutions(source, append(prefix, accepted...))["rows"])
}
