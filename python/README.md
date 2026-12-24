# algoux-standard-ranklist-utils

Python utilities for Standard Ranklist (srk).

Supported srk versions: `>=0.3.0 <0.5.0`.

## Install

```shell
pip install algoux-standard-ranklist-utils
```

## Usage Sample

```python
from standard_ranklist_utils import diagnose_ranklist, format_time_duration, patch_ranklist, resolve_text, sort_rows

format_time_duration([1.5, "h"], "min")  # 90
resolve_text({"fallback": "English", "zh-CN": "中文"}, ["zh-CN"])  # 中文
sorter = ranklist.get("sorter") or {}
if sorter.get("algorithm") == "ICPC":
    sort_rows(ranklist["rows"], {**sorter["config"], "version": ranklist["version"]})
elif sorter.get("algorithm") == "score":
    criteria = sorter["config"].get("sortCriteria", ["scoreValue.desc"])
    sort_rows(ranklist["rows"], {"sortCriteria": criteria})
diagnostics = diagnose_ranklist(ranklist)
patched = patch_ranklist(ranklist, {"type": "srk-patch", "version": 1, "operations": []})
```

## SRK 0.4.x

The 0.4.x utilities also accept 0.3.x ranklists. Existing tuple durations remain valid.
For fractional seconds in new strings, prefer groups of three digits, e.g. `0:00:00.100`
for 100 ms. Shorter forms such as `0:00:00.1` parse to the same value.

## Utilities

### formatters

- `parse_time_duration` accepts a tuple or a signed `H:MM:SS` string with an optional 1–9 digit fraction.
  It returns the value and declared unit. String fractions use `ms`, `us` or `ns` according to digit count.
- `format_time_duration`: Convert an srk `TimeDuration` between `ns`, `us`, `ms`, `s`, `m` / `min`, `h` and `d`.
- `pre_zero_fill`: Left-pad a number with zeroes for fixed-width display.
- `sec_to_time_str`: Format elapsed seconds as a ranklist time string such as `1:02:03` or `1D 1:02:03`.
- `number_to_alphabet`: Convert a zero-based problem index to an alphabetic alias such as `A`, `Z`, or `AA`.
- `alphabet_to_number`: Convert an alphabetic problem alias back to a zero-based index.

### resolvers

- `resolve_text`: Resolve plain or i18n srk text using explicit language preferences and fallback text.
- `resolve_contributor`: Parse a contributor string into `name`, optional `email`, and optional `url`.
- `resolve_color`: Normalize an srk color value to a CSS color string.
- `resolve_theme_color`: Expand a single color or theme color object into explicit light and dark colors.
- `resolve_style`: Resolve text/background style colors and auto-pick readable text color when needed.
- `resolve_user_markers`: Resolve a user's marker IDs to marker definitions from the ranklist config.

### ranklist

- `can_regenerate_ranklist` checks whether this SRK version and sorter support replay.
- `get_sorted_calculated_raw_solutions` builds a chronological timeline from rows. For an accepted summary
  without details, it reconstructs rejections from `tries` at the recorded acceptance time.
- `filter_solutions_until` returns the prefix of a sorted timeline up to and including a cutoff.
- `calculate_problem_statistics` counts accepted and submitted totals per problem from row summaries.
- `sort_rows`: Sort rows in place using `sortCriteria`. Pass the SRK `version` in the options for legacy defaults.
- `regenerate_ranklist_by_solutions`: Rebuild rows, scores, sorting, and problem statistics from solution tetrads.
- `regenerate_rows_by_incremental_solutions`: Apply incremental solution tetrads to existing rows and re-sort them.
- `convert_to_static_ranklist`: Add precomputed per-series rank values and segment indexes to each row.

ICPC sorting from SRK 0.4.0 and standalone row sorting default to `scoreValue.desc`, `scoreTime.asc`, then `lastAccepted.asc`.
Earlier ranklists default to the first two. An explicit list sets both order and tie criteria.
The last acceptance is the latest first AC or FB across solved problems, excluding frozen results and
repeat submissions.

The `score` sorter defaults to `["scoreValue.desc"]`. From SRK 0.4.1, set `sorter.config.sortCriteria`
to `["scoreValue.desc", "scoreTime.asc"]` to break ties by stored total time at full precision.
Only these two criteria are supported. Missing time counts as zero. Static conversion preserves
row order and uses the selected criteria for ties in every series.

Replay counts frozen submissions on unresolved problems. When a problem is solved, a previous `?`
incurs no penalty by default. Omitting `?` from an explicit `noPenaltyResults` list makes it count.
This fixes overcounted penalties on mixed frozen and accepted histories, including in 0.3.x data.

When set, `rankingTimePrecision` converts total penalty and the last effective acceptance to the same unit.
`rankingTimeRounding` rounds each value independently using `floor` (default), `ceil` or `round`.
For example, equal totals and last solves at `1:32:09` and `1:32:59` tie under `min` with `floor`.
With no ranking precision, both times retain their full precision and the rounding setting has no effect.
These comparisons leave the displayed score and submission times unchanged. `timePrecision` and
`timeRounding` still apply separately when computing each problem's contribution to the total.

### CCPC26 display layout

- `get_ccpc26_problem_layout(ranklist)`: Compute the revealed/hidden original problem indexes from a complete current
  SRK 0.3.14 CCPC26 snapshot. Returns `None` without the standard ICPC CCPC26 configuration.
- `get_ccpc26_row_problem_order(statuses, layout)`: Return the revealed prefix followed by hidden accepted, attempted,
  and untouched problems, using accepted/latest-submission times and stable original-index ties.
- `CCPC26ProblemLayout`: Exported `TypedDict` with `revealedProblemIndexes` and `hiddenProblemIndexes` lists.

```python
from standard_ranklist_utils import get_ccpc26_problem_layout, get_ccpc26_row_problem_order

layout = get_ccpc26_problem_layout(ranklist)
if layout is not None:
    for row in ranklist["rows"]:
        indexes = get_ccpc26_row_problem_order(row["statuses"], layout)
        # Use these original indexes to render each row without rearranging its data.
```

The helpers are pure: they neither mutate the input nor retain reveal history. The application controls whether CCPC26
is active and when freeze timing restores ordinary display; compute the layout before filtering rows for display.
Count and ratio thresholds use OR, have no implicit 50/0.2 defaults, and honor official-only, denominator and rounding
options. An empty threshold object reveals nothing; a configured zero threshold is applied literally.
See [the cross-language display contract](../docs/ccpc26-display-helpers.md) for time precedence and missing-time behavior.

### diagnostics and patch

- `diagnose_ranklist`: Inspect SRK completeness/correctness and return structured issues plus repair suggestions.
- `patch_ranklist`: Apply a pure `srk-patch` object to a deep-copied ranklist.
- `create_ranklist_patch_from_diagnostics`: Convert diagnostic suggestions into an applicable `srk-patch`.
