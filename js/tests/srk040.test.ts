import assert from 'node:assert/strict';
import { test } from 'node:test';
import type * as srk from '@algoux/standard-ranklist';
import { ranklistSortOptions } from '../src/icpc';
import {
  convertToStaticRanklist,
  diagnoseRanklist,
  formatTimeDuration,
  parseTimeDuration,
  sortRows,
  regenerateRanklistBySolutions,
  regenerateRowsByIncrementalSolutions,
  getSortedCalculatedRawSolutions,
  filterSolutionsUntil,
  CalculatedSolutionTetrad,
} from '../src';

test('signed tuples, minute aliases, signed strings, fractional padding and invalid clocks', () => {
  assert.deepEqual(parseTimeDuration('11:05:04'), [39904, 's']);
  assert.deepEqual(parseTimeDuration('0:00:01.1'), [1100, 'ms']);
  assert.deepEqual(parseTimeDuration('0:00:00.0012'), [1200, 'us']);
  assert.deepEqual(parseTimeDuration('-0:00:00.000000001'), [-1, 'ns']);
  assert.equal(formatTimeDuration('-0:14:50', 's'), -890);
  assert.equal(formatTimeDuration('0:00:01.123456789', 'ns'), 1123456789);
  assert.equal(formatTimeDuration([1.001, 's'], 'ms'), 1001);
  assert.equal(formatTimeDuration([1, 'm'], 'min'), 1);
  assert.equal(formatTimeDuration([1, 'd'], 'm'), 1440);
  assert.equal(formatTimeDuration([1, 'ns'], 'us'), 0.001);
  for (const input of [
    '5:04',
    '1:00:60',
    '1:60:01',
    ' 0:00:00',
    '0:00:00.',
    '0:00:00.1234567890',
    '0:0:0',
    '+0:00:00',
    '',
  ]) {
    assert.throws(() => parseTimeDuration(input));
  }
});

const legacy: srk.SorterICPC['config']['sortCriteria'] = ['scoreValue.desc', 'scoreTime.asc'];
function sample(config: srk.SorterICPC['config'] = {}, version = '0.4.0'): srk.Ranklist {
  return {
    type: 'general',
    version,
    contest: { title: 'T', startAt: '2026-01-01T00:00:00Z', duration: '5:00:00' },
    sorter: { algorithm: 'ICPC', config },
    problems: [{}, {}, {}],
    series: [
      { rule: { preset: 'Normal' } },
      { rule: { preset: 'UniqByUserField', options: { field: 'organization' } } },
      { rule: { preset: 'ICPC', options: { count: { value: [1] } } }, segments: [{ title: 'Gold' }] },
      { rule: { preset: 'ICPC', options: { filter: { byMarker: 'x' } } } },
    ],
    rows: ['a', 'b', 'c'].map((id) => ({
      user: { id, name: id, organization: id, markers: ['x'] },
      score: { value: 0, time: [0, 'ms'] },
      statuses: Array.from({ length: 3 }, () => ({ result: null, solutions: [] })),
    })),
  };
}
const submissions: CalculatedSolutionTetrad[] = [
  ['a', 0, 'AC', '0:01:00'],
  ['b', 0, 'FB', [2, 'm']],
  ['c', 0, 'AC', [2, 'min']],
  ['b', 1, 'AC', '0:03:00.000000001'],
  ['c', 1, 'AC', [180000000001, 'ns']],
  ['a', 1, 'AC', [4, 'min']],
  ['b', 0, 'AC', [5, 'min']],
  ['c', 2, '?', [6, 'min']],
];

test('full and incremental order, frozen cells, duplicate AC, all series, tie gaps and legacy defaults', () => {
  const input = sample({ timePrecision: 'min' });
  const full = regenerateRanklistBySolutions(input, submissions);
  const incremental = regenerateRowsByIncrementalSolutions(input, submissions);
  assert.deepEqual(full.rows, incremental);
  assert.deepEqual(
    full.rows.map((r) => r.user.id),
    ['b', 'c', 'a'],
  );
  const ranked = convertToStaticRanklist(full);
  assert.deepEqual(
    ranked.rows.map((r) => r.rankValues.map((v) => v.rank)),
    [
      [1, 1, 1, 1],
      [1, 1, 1, 1],
      [3, 3, 3, 3],
    ],
  );
  assert.deepEqual(
    ranked.rows.map((r) => r.rankValues[2].segmentIndex),
    [0, 0, null],
  );
  const reversed = { ...full, rows: full.rows.slice().reverse() };
  assert.ok(diagnoseRanklist(reversed).issues.some((i) => i.code === 'ROW_ORDER_MISMATCH'));
  for (const old of [
    sample({ timePrecision: 'min' }, '0.3.14'),
    sample({ timePrecision: 'min', sortCriteria: legacy }),
  ]) {
    const before = regenerateRanklistBySolutions(old, submissions);
    assert.deepEqual(
      before.rows.map((r) => r.user.id),
      ['a', 'b', 'c'],
    );
    assert.deepEqual(
      convertToStaticRanklist(before).rows.map((r) => r.rankValues[2].rank),
      [1, 1, 1],
    );
    assert.ok(!diagnoseRanklist(before).issues.some((i) => i.code === 'ROW_ORDER_MISMATCH'));
  }
});

test('configured order replaces defaults, with ranking precision independent of scoring', () => {
  const input = sample({ rankingTimePrecision: 'm' });
  const full = regenerateRanklistBySolutions(input, submissions);
  assert.deepEqual(
    full.rows.map((r) => r.user.id),
    ['b', 'c', 'a'],
  );
  assert.deepEqual(
    sortRows([...full.rows], { sortCriteria: ['scoreTime.asc'] }).map((r) => r.user.id),
    ['a', 'b', 'c'],
  );
  assert.deepEqual(
    sortRows([...full.rows], { sortCriteria: ['lastAccepted.asc', 'scoreTime.asc'] }).map((r) => r.user.id),
    ['b', 'c', 'a'],
  );
  assert.deepEqual(
    convertToStaticRanklist({
      ...full,
      sorter: { algorithm: 'ICPC', config: { sortCriteria: ['scoreValue.desc'] } },
    }).rows.map((r) => r.rankValues[0].rank),
    [1, 1, 1],
  );
  const summary = full.rows.map((r) => ({ ...r, statuses: r.statuses.map((s) => ({ ...s, solutions: undefined })) }));
  const updated = regenerateRowsByIncrementalSolutions({ ...full, rows: summary }, [['b', 1, 'AC', '1:00:00']]);
  assert.deepEqual(
    updated.map((r) => r.user.id),
    ['b', 'c', 'a'],
  );
  assert.equal(updated[0].statuses[1].solutions?.[0].time, '0:03:00.000000001');
  assert.equal(summary[0].statuses[1].solutions, undefined);
  assert.deepEqual(
    sortRows(summary.reverse(), { rankingTimePrecision: 'min' }).map((r) => r.user.id),
    ['c', 'b', 'a'],
  );
});

test('ranking minutes merge both time keys without changing scores or submission history', () => {
  const timeline: CalculatedSolutionTetrad[] = [
    ['b', 0, 'FB', [1727567, 'ms']],
    ['a', 0, 'AC', '0:28:49.143'],
    ['c', 0, 'AC', [29, 'min']],
    ['a', 0, 'AC', [31, 'min']],
    ['b', 1, '?', [32, 'min']],
  ];
  const input = sample({ rankingTimePrecision: 'min' });
  const full = regenerateRanklistBySolutions(input, timeline);
  assert.deepEqual(full.rows, regenerateRowsByIncrementalSolutions(input, timeline));
  const earlier = regenerateRanklistBySolutions(input, timeline.slice(0, 3));
  assert.deepEqual(full.rows, regenerateRowsByIncrementalSolutions(earlier, timeline.slice(3)));
  assert.deepEqual(
    full.rows.map((r) => r.user.id),
    ['a', 'b', 'c'],
  );
  assert.deepEqual(
    full.rows.map((r) => r.score.time),
    [
      [1729143, 'ms'],
      [1727567, 'ms'],
      [1740000, 'ms'],
    ],
  );
  assert.deepEqual(getSortedCalculatedRawSolutions(full.rows), timeline);
  const ranked = convertToStaticRanklist(full);
  for (const column of input.series.keys()) {
    assert.deepEqual(
      ranked.rows.map((r) => r.rankValues[column].rank),
      [1, 1, 3],
    );
  }
  assert.deepEqual(
    ranked.rows.map((r) => r.rankValues[2].segmentIndex),
    [0, 0, null],
  );
  assert.equal(diagnoseRanklist(full).correctness.checks.rowOrder.status, 'pass');
  const raw = { ...full, sorter: { algorithm: 'ICPC' as const, config: {} } };
  assert.equal(diagnoseRanklist(raw).correctness.checks.rowOrder.status, 'fail');
  assert.deepEqual(
    sortRows([...raw.rows]).map((r) => r.user.id),
    ['b', 'a', 'c'],
  );
});

test('rank rounding applies to the effective last AC independently of per-problem rounding', () => {
  const timeline: CalculatedSolutionTetrad[] = [
    ['c', 0, 'FB', [1, 'm']],
    ['b', 0, 'AC', [89999999999, 'ns']],
    ['a', 0, 'AC', '0:01:30'],
  ];
  for (const [config, ids, ranks] of [
    [{ rankingTimePrecision: 'min' }, ['a', 'b', 'c'], [1, 1, 1]],
    [{ rankingTimePrecision: 'm', rankingTimeRounding: 'ceil' }, ['c', 'a', 'b'], [1, 2, 2]],
    [{ rankingTimePrecision: 'min', rankingTimeRounding: 'round' }, ['b', 'c', 'a'], [1, 1, 3]],
    [{ rankingTimeRounding: 'ceil' }, ['c', 'b', 'a'], [1, 2, 3]],
  ] as const) {
    const input = sample({ timePrecision: 'min', timeRounding: 'floor', ...config });
    const full = regenerateRanklistBySolutions(input, timeline);
    assert.deepEqual(
      full.rows.map((r) => r.user.id),
      ids,
    );
    assert.deepEqual(
      full.rows.map((r) => r.score.time),
      [
        [60000, 'ms'],
        [60000, 'ms'],
        [60000, 'ms'],
      ],
    );
    assert.deepEqual(
      convertToStaticRanklist(full).rows.map((r) => r.rankValues[2].rank),
      ranks,
    );
    assert.deepEqual(full.rows, regenerateRowsByIncrementalSolutions(input, timeline));
  }
  for (const input of [
    sample({ rankingTimePrecision: 'min', rankingTimeRounding: 'round' }, '0.3.14'),
    sample({ rankingTimePrecision: 'min', rankingTimeRounding: 'round', sortCriteria: legacy }),
  ]) {
    const full = regenerateRanklistBySolutions(input, timeline);
    assert.deepEqual(
      full.rows.map((r) => r.user.id),
      ['b', 'c', 'a'],
    );
    assert.deepEqual(
      convertToStaticRanklist(full).rows.map((r) => r.rankValues[0].rank),
      [1, 1, 3],
    );
  }
});

test('custom lastAccepted-only order honors ranking precision including milliseconds', () => {
  const input = sample({ sortCriteria: ['lastAccepted.asc'], rankingTimePrecision: 'ms' });
  const [later, earlier, boundary] = input.rows;
  later.statuses = [{ result: 'AC', time: [1999, 'us'] }];
  earlier.statuses = [{ result: 'FB', time: [1, 'ms'] }];
  boundary.statuses = [{ result: 'AC', time: [2, 'ms'] }];
  later.score = { value: 1, time: [1, 'h'] };
  const rows = sortRows([...input.rows], input.sorter!.config);
  assert.deepEqual(rows, [later, earlier, boundary]);
  assert.deepEqual(
    convertToStaticRanklist(input).rows.map((r) => r.rankValues[0].rank),
    [1, 1, 3],
  );
});

test('zero and mixed times in timeline, inclusive cutoff, nanosecond sums, rounding and diagnostics', () => {
  const input = sample({ penalty: '0:00:00.000000001' });
  input.rows[0].statuses = [
    { result: 'AC', time: [0, 's'] },
    { result: 'AC', time: '0:00:00.000000002', tries: 2 },
    { result: 'RJ', solutions: [{ result: 'WA', time: '-0:00:01' }] },
  ];
  const timeline = getSortedCalculatedRawSolutions(input.rows);
  assert.deepEqual(
    timeline.map((t) => t[2]),
    ['WA', 'AC', 'RJ', 'AC'],
  );
  assert.equal(filterSolutionsUntil(timeline, '0:00:00.000000001').length, 2);
  const full = regenerateRanklistBySolutions(input, timeline);
  assert.deepEqual(full.rows[0].score.time, [0.000003, 'ms']);
  const diag = diagnoseRanklist(full);
  assert.equal(diag.summary.precision.solutionTime.actualUnit, 'ns');
  assert.ok(!diag.issues.some((i) => i.code === 'SCORE_MISMATCH'));
  const rounded = regenerateRanklistBySolutions(sample({ timePrecision: 'ms', timeRounding: 'ceil' }), [
    ['a', 0, 'AC', '0:00:00.000000001'],
  ]);
  assert.deepEqual(rounded.rows[0].score.time, [1, 'ms']);
});

test('score-only rankings ignore penalties in every series', () => {
  const r = sample();
  r.sorter = { algorithm: 'score', config: {} };
  r.rows[0].score = { value: 1, time: '0:02:00' };
  r.rows[1].score = { value: 1, time: [1, 'min'] };
  const ranked = convertToStaticRanklist(r);
  for (const column of r.series.keys()) {
    assert.deepEqual(
      ranked.rows.map((row) => row.rankValues[column].rank),
      [1, 1, 3],
    );
  }
});

test('score criteria use stored seconds for ordering and ties across series', () => {
  const r = sample({}, '0.4.1');
  r.rows.push({ ...r.rows[0], user: { ...r.rows[0].user, id: 'd', organization: 'd' } });
  r.rows[0].score = { value: 140, time: [62, 's'] };
  r.rows[1].score = { value: 140, time: '0:01:01' };
  r.rows[2].score = { value: 140, time: [61, 's'] };
  r.rows[1].statuses[0] = { result: 'AC', time: [60, 's'] };
  r.rows[1].statuses[1] = { result: 'RJ', score: 40 };
  r.sorter = { algorithm: 'score', config: { sortCriteria: ['scoreValue.desc', 'scoreTime.asc'] } };
  const rows = sortRows([...r.rows], ranklistSortOptions(r));
  assert.deepEqual(rows.map((row) => row.user.id), ['b', 'c', 'a', 'd']);
  const ranked = convertToStaticRanklist({ ...r, rows });
  for (const column of r.series.keys()) {
    assert.deepEqual(ranked.rows.map((row) => row.rankValues[column].rank), [1, 1, 3, 4]);
  }
  assert.equal(ranked.rows[0].statuses[1].score, 40);
  assert.deepEqual(ranked.rows[2].score.time, [62, 's']);
  for (const config of [{}, { sortCriteria: [] }, { sortCriteria: ['lastAccepted.asc'] }]) {
    r.sorter = { algorithm: 'score', config } as srk.SorterScore;
    assert.deepEqual(convertToStaticRanklist(r).rows.map((row) => row.rankValues[0].rank), [1, 1, 1, 4]);
  }
});

test('partial or missing history never promotes a duplicate solve to the original acceptance', () => {
  for (const time of [undefined, '0:00:15'] as const) {
    for (const history of [[], [{ result: 'WA' as const, time: '0:00:10' }]]) {
      const r = sample();
      r.rows[0].statuses[0] = { result: 'FB', time, tries: 2, solutions: history };
      r.rows[0].score = { value: 1, time: '0:20:15' };
      const row = regenerateRowsByIncrementalSolutions(r, [['a', 0, 'AC', '0:40:00']])[0];
      const solves = row.statuses[0].solutions?.filter((s) => s.result === 'FB' || s.result === 'AC');
      assert.deepEqual(
        solves?.map((s) => s.time),
        time == null ? [] : [time, '0:40:00'],
      );
      assert.deepEqual(row.score, r.rows[0].score);
      assert.deepEqual(row.statuses[0].solutions?.slice(0, history.length), history);
      assert.equal(
        history.some((s) => s.result !== 'WA'),
        false,
      );
    }
  }
});

test('frozen attempts remain visible until acceptance and only count toward configured penalties', () => {
  const events: CalculatedSolutionTetrad[] = [
    ['a', 0, 'WA', '0:01:00'],
    ['a', 0, '?', '0:02:00'],
    ['a', 0, 'FB', '0:03:00'],
    ['a', 0, '?', '0:04:00'],
  ];
  for (const penalize of [false, true]) {
    const input = sample(penalize ? { noPenaltyResults: [] } : {});
    const partial = regenerateRanklistBySolutions(input, events.slice(0, 2));
    const full = regenerateRanklistBySolutions(input, events);
    assert.equal(partial.rows[0].statuses[0].tries, 2);
    assert.equal(full.rows[0].statuses[0].tries, penalize ? 3 : 2);
    assert.deepEqual(full.rows[0].score.time, [60000 * (penalize ? 43 : 23), 'ms']);
    assert.deepEqual(full.problems[0].statistics, { accepted: 1, submitted: penalize ? 3 : 2 });
    assert.deepEqual(regenerateRowsByIncrementalSolutions(partial, events.slice(2)), full.rows);
    if (!penalize) {
      const prior = structuredClone(partial);
      prior.rows[0].statuses[0].tries = 1;
      assert.deepEqual(regenerateRowsByIncrementalSolutions(prior, events.slice(2)), full.rows);
    }
    for (const board of [partial, full]) {
      assert.ok(!diagnoseRanklist(board).issues.some((i) => i.code === 'STATUS_SUMMARY_MISMATCH'));
    }
  }
});

test('diagnostics distinguish a nanosecond discrepancy from a coarse whole-minute summary', () => {
  const board = regenerateRanklistBySolutions(sample(), [['a', 0, 'AC', '0:01:15.000000001']]);
  for (const [time, mismatch] of [
    [1, false],
    [1.25, true],
  ] as const) {
    board.rows[0].statuses[0].time = [time, 'min'];
    assert.equal(
      diagnoseRanklist(board).issues.some((i) => i.code === 'STATUS_SUMMARY_MISMATCH'),
      mismatch,
    );
  }
});
