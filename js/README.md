# @algoux/standard-ranklist-utils

JavaScript and TypeScript utilities for Standard Ranklist (srk).

Supported SRK documents span `>=0.3.0 <0.5.0`. Install the `^0.4.1` specification package for TypeScript declarations, including when reading 0.3.x documents.

## Install

```shell
npm i -S @algoux/standard-ranklist@^0.4.1 @algoux/standard-ranklist-utils@^0.4.1
```

## Usage Sample

```ts
import {
  convertToStaticRanklist,
  diagnoseRanklist,
  formatTimeDuration,
  patchRanklist,
  resolveText,
  sortRows,
} from '@algoux/standard-ranklist-utils';

formatTimeDuration([1.5, 'h'], 'min'); // 90
resolveText({ fallback: 'English', 'zh-CN': '中文' }, ['zh-CN']); // 中文
if (ranklist.sorter?.algorithm === 'ICPC') {
  sortRows(ranklist.rows, { ...ranklist.sorter.config, version: ranklist.version });
} else if (ranklist.sorter?.algorithm === 'score') {
  sortRows(ranklist.rows, { sortCriteria: ranklist.sorter.config.sortCriteria ?? ['scoreValue.desc'] });
}
diagnoseRanklist(ranklist); // structured diagnostics for srk completeness/correctness
patchRanklist(ranklist, {
  type: 'srk-patch',
  version: 1,
  operations: [
    { op: 'set', target: { type: 'contest', path: ['banner'] }, value: 'https://example.com/banner.png' },
    { op: 'set', target: { type: 'sorter', path: 'config.noPenaltyResults' }, value: ['FB', 'AC', '?', null] },
  ],
}); // returns a patched copy without mutating ranklist
```

## CLI

This package provides structured JavaScript and TypeScript APIs. Command-line usage is owned by the standalone
`@algoux/standard-ranklist-cli` package, which exposes the `srk` command.

## Utilities

### formatters

For new duration strings, prefer three, six or nine fractional digits. Both `0:00:00.100` and `0:00:00.1`
represent 100 ms.

- parseTimeDuration validates tuples and normalizes signed H:MM:SS strings with up to nine fractional digits into s, ms, us or ns tuples.
- formatTimeDuration converts either form to ns, us, ms (default), s, m/min, h or d. The legacy ms target bypasses the optional formatter.
- `preZeroFill`: Left-pad a number with zeroes for fixed-width display.
- `secToTimeStr`: Format elapsed seconds as a ranklist time string such as `1:02:03` or `1D 1:02:03`.
- `numberToAlphabet`: Convert a zero-based problem index to an alphabetic alias such as `A`, `Z`, or `AA`.
- `alphabetToNumber`: Convert an alphabetic problem alias back to a zero-based index.

### resolvers

- `resolveText`: Resolve plain or i18n srk text using browser language preferences and fallback text.
- `resolveContributor`: Parse a contributor string into `name`, optional `email`, and optional `url`.
- `resolveColor`: Normalize an srk color value to a CSS color string.
- `resolveThemeColor`: Expand a single color or theme color object into explicit light and dark colors.
- `resolveStyle`: Resolve text/background style colors and auto-pick readable text color when needed.
- `resolveUserMarkers`: Resolve a user's marker IDs to marker definitions from the ranklist config.

### ranklist

- `canRegenerateRanklist`: Check whether a ranklist version and sorter support ICPC regeneration.
- `getSortedCalculatedRawSolutions`: Extract and sort a submission timeline from ranklist rows.
- `filterSolutionsUntil`: Keep only solutions submitted at or before a given contest time.
- `sortRows`: Sort in place using `sortCriteria`. ICPC ranklists from SRK 0.4.0 and standalone calls compare score, total penalty and last effective acceptance by default. Pass the SRK version to retain the two-level default before 0.4.0.
- `calculateProblemStatistics`: Calculate accepted/submitted totals from the result and tries in each status summary.
- `regenerateRanklistBySolutions`: Rebuild rows, scores, sorting, and problem statistics from solution tetrads.
- `regenerateRowsByIncrementalSolutions`: Apply incremental solution tetrads to existing rows and re-sort them.
- `convertToStaticRanklist`: Add precomputed per-series rank values and segment indexes to each row.

#### Compatibility notes

The `score` sorter defaults to `["scoreValue.desc"]`. From SRK 0.4.1, set `sorter.config.sortCriteria`
to `["scoreValue.desc", "scoreTime.asc"]` to break ties by stored total time without rounding.
Only these two criteria are supported. Missing time counts as zero. Static conversion preserves
row order and uses the selected criteria for ties in every series. For nanosecond comparisons,
JavaScript cannot distinguish every pair of adjacent nanoseconds beyond `2^53` ns (about 104 days).

In ICPC replay, unresolved `?` attempts remain visible on unsolved
problems. On the first AC or FB, the default `noPenaltyResults` excludes `?` from effective attempts and penalty.
These corrections also apply to 0.3.x documents. To count frozen attempts, omit `?` from an explicit
`noPenaltyResults` list.

#### ICPC time comparisons

`timePrecision` and `timeRounding` apply when scoring each problem. To decide ties, `rankingTimePrecision` converts
the total penalty and last effective acceptance to the same unit. Each is rounded separately using
`rankingTimeRounding` (`floor` by default, or `ceil` or `round`). If `rankingTimePrecision` is absent the comparator
uses full precision, even when a rounding method was supplied. Neither setting rewrites the times in the data.

The last effective acceptance is the latest first AC or FB across solved problems. The comparator uses the
chronological submission history when present, falling back to the accepted status time. It skips duplicates,
frozen results and missing times, returning zero if no accepted time is known.

For example, two teams with identical solved counts and penalty, finishing at `0:28:47.567` and `0:28:49.143`,
tie with `rankingTimePrecision: 'min'` and the default rounding method. At full precision the earlier team ranks
higher. Static conversion preserves row order, so sort before converting a ranklist with new criteria.

```ts
if (ranklist.sorter?.algorithm === 'ICPC') {
  const config = { ...ranklist.sorter.config, rankingTimePrecision: 'min' as const };
  const rows = sortRows([...ranklist.rows], { ...config, version: ranklist.version });
  const ranked = convertToStaticRanklist({ ...ranklist, rows, sorter: { algorithm: 'ICPC', config } });
}
```

### ccpc26

- `getCCPC26ProblemLayout`: Calculate revealed/hidden problem indexes from the complete current ranklist snapshot and the
  standard `sorter.config.extendedAlgorithms` CCPC26 configuration; return `undefined` when that configuration is absent.
- `getCCPC26RowProblemOrder`: Return a row's display indexes, keeping the shared revealed prefix and ordering hidden
  problems by accepted time, latest submission time, then unsubmitted problem order.
- `CCPC26ProblemLayout`: The exported `{ revealedProblemIndexes: number[], hiddenProblemIndexes: number[] }` type.

```ts
const layout = getCCPC26ProblemLayout(ranklist);
const problemIndexes = layout && getCCPC26RowProblemOrder(ranklist.rows[0].statuses, layout);
```

Compute the layout before applying display filters. Both helpers preserve input objects and original problem indexes;
callers decide whether CCPC26 display is enabled and when the contest reaches its freeze. Threshold conditions are ORed,
with `floor`, `all`, and `includeOfficialOnly: false` as defaults. No count or ratio default is added, and zero thresholds
are applied literally. A submitted team includes teams with only no-penalty submissions such as CE.

Accepted ordering prefers `status.time`, falling back to the earliest AC/FB in solution history. Other attempted problems
use the latest detailed submission time, or `status.time` when history is absent. Missing/invalid times sort after known
times in the same group; equal times and unsubmitted problems use original index order. Full solution histories are needed
for exact latest-submission ordering.

### diagnostics

- `diagnoseRanklist`: Return a machine-friendly diagnostics object with precision summary, completeness checks, correctness checks, repair suggestions, and a flat `issues[]` index.

### patch

- `patchRanklist`: Apply an SRK patch object and return a new ranklist without mutating the input.
- `createRanklistPatchFromDiagnostics`: Convert safe diagnostic suggestions into a reusable SRK patch object.
