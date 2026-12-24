import type * as srk from '@algoux/standard-ranklist';
import semver from 'semver';
import { formatTimeDuration } from './formatters';

type Config = srk.SorterICPC['config'];
export type SortOptions = Pick<Config, 'sortCriteria' | 'rankingTimePrecision' | 'rankingTimeRounding'> & {
  /** Omit for the current defaults when sorting standalone rows. */
  version?: string;
};

const legacy: NonNullable<Config['sortCriteria']> = ['scoreValue.desc', 'scoreTime.asc'];
const current: NonNullable<Config['sortCriteria']> = [...legacy, 'lastAccepted.asc'];

export function ranklistSortOptions(ranklist: srk.Ranklist): SortOptions {
  if (ranklist.sorter?.algorithm === 'score') {
    const criteria = ranklist.sorter.config?.sortCriteria;
    if (Array.isArray(criteria) && criteria.length && criteria.every((key) => legacy.includes(key))) {
      return { sortCriteria: criteria };
    }
    return { sortCriteria: ['scoreValue.desc'] };
  }
  return ranklist.sorter?.algorithm === 'ICPC'
    ? { ...ranklist.sorter.config, version: ranklist.version }
    : { sortCriteria: legacy };
}

function lastAccepted(row: srk.RanklistRow, unit: srk.TimeUnit): number {
  let last: number | undefined;
  for (const status of row.statuses) {
    if (status.result !== 'AC' && status.result !== 'FB') continue;
    // Histories are chronological. The summary can be less precise than the actual submission.
    const first = status.solutions?.find((solution) => solution.result === 'AC' || solution.result === 'FB');
    const time = first?.time ?? status.time;
    if (time == null) continue;
    const accepted = formatTimeDuration(time, unit);
    if (last === undefined || accepted > last) last = accepted;
  }
  return last ?? 0;
}

/** One comparator for sorting, tied ranks and diagnostics. Caches live for a single operation. */
export function rowComparator(options: SortOptions) {
  const { version, sortCriteria, rankingTimePrecision, rankingTimeRounding = 'floor' } = options;
  const criteria = sortCriteria?.length
    ? sortCriteria
    : version === undefined || (semver.valid(version) && semver.gte(version, '0.4.0'))
    ? current
    : legacy;
  // The two time keys share ranking precision, independent of per-problem scoring precision.
  const unit = rankingTimePrecision || 'ns';
  const round = rankingTimePrecision ? Math[rankingTimeRounding] : (value: number) => value;
  const last = new Map<srk.RanklistRow, number>();
  function accepted(row: srk.RanklistRow) {
    if (!last.has(row)) last.set(row, round(lastAccepted(row, unit)));
    return last.get(row)!;
  }
  function penalty(row: srk.RanklistRow) {
    return row.score.time == null ? 0 : round(formatTimeDuration(row.score.time, unit));
  }
  return (a: srk.RanklistRow, b: srk.RanklistRow) => {
    for (const criterion of criteria) {
      let diff: number;
      switch (criterion) {
        case 'scoreValue.desc':
          diff = b.score.value - a.score.value;
          break;
        case 'scoreTime.asc':
          diff = penalty(a) - penalty(b);
          break;
        case 'lastAccepted.asc':
          diff = accepted(a) - accepted(b);
          break;
        default:
          throw new Error('Unknown ICPC sort criterion ' + criterion);
      }
      if (diff !== 0) return diff;
    }
    return 0;
  };
}

// Frozen attempts remain visible on an unsolved cell. On the first acceptance only
// effective attempts contribute to tries, and thus to the score and statistics.
export function acceptedTries(
  tries: number,
  solutions: srk.Solution[],
  config: { noPenaltyResults?: readonly (string | null)[] },
) {
  const exempt = config.noPenaltyResults;
  if (!exempt?.includes('?')) return tries + 1;
  let rejected = 0;
  for (const { result } of solutions) {
    if (result === 'AC' || result === 'FB') break;
    if (result === '?') tries--;
    else if (result && !exempt.includes(result)) rejected++;
  }
  // Some input summaries already excluded frozen attempts. Never erase a known rejection.
  return Math.max(rejected, tries) + 1;
}

/** Sum in nanoseconds and convert to the established millisecond tuple only at the row boundary. */
export function problemPenaltyNs(
  time: srk.TimeDuration,
  extraTries: number,
  config: Pick<Config, 'timePrecision' | 'timeRounding' | 'penalty'>,
) {
  const { timePrecision, timeRounding = 'floor', penalty = [20, 'min'] } = config;
  const accepted: srk.TimeDuration = timePrecision
    ? [Math[timeRounding](formatTimeDuration(time, timePrecision)), timePrecision]
    : time;
  return formatTimeDuration(accepted, 'ns') + extraTries * formatTimeDuration(penalty, 'ns');
}
