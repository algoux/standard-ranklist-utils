import type * as srk from '@algoux/standard-ranklist';
import BigNumber from 'bignumber.js';

const UNIT_NS: Record<srk.TimeUnit, number> = {
  ns: 1,
  us: 1e3,
  ms: 1e6,
  s: 1e9,
  m: 60e9,
  min: 60e9,
  h: 3600e9,
  d: 86400e9,
};

/** Validate a tuple or normalize a signed H:MM:SS[.fraction] string without losing its declared precision. */
export function parseTimeDuration(time: srk.TimeDuration): [number, srk.TimeUnit] {
  if (typeof time === 'string') {
    const match = /^(-?)(\d+):([0-5]\d):([0-5]\d)(?:\.(\d{1,9}))?$/.exec(time);
    if (!match) throw new Error('Invalid time duration ' + time);
    const [, sign, h, m, s, fraction = ''] = match;
    const group = Math.ceil(fraction.length / 3);
    const unit = (['s', 'ms', 'us', 'ns'] as const)[group];
    const value = (+h * 3600 + +m * 60 + +s) * 1000 ** group + Number(fraction.padEnd(3 * group, '0'));
    if (!Number.isFinite(value)) throw new Error('Invalid source time value ' + time);
    return [sign && value ? -value : value, unit];
  }
  if (!Array.isArray(time) || time.length !== 2 || !Number.isFinite(time[0])) {
    throw new Error('Invalid source time value');
  }
  if (typeof time[1] !== 'string' || !Object.prototype.hasOwnProperty.call(UNIT_NS, time[1])) {
    throw new Error('Invalid source time unit ' + time[1]);
  }
  return time;
}

/**
 * Convert a duration to a numeric value. As in 0.3, the ms target always returns the unrounded value.
 * Explicit ICPC precision settings apply their own rounding after conversion.
 */
export function formatTimeDuration(
  time: srk.TimeDuration,
  targetUnit: srk.TimeUnit = 'ms',
  fmt: (num: number) => number = (num) => num,
): number {
  const [value, unit] = parseTimeDuration(time);
  if (typeof targetUnit !== 'string' || !Object.prototype.hasOwnProperty.call(UNIT_NS, targetUnit)) {
    throw new Error('Invalid target time unit ' + targetUnit);
  }
  const from = UNIT_NS[unit];
  const to = UNIT_NS[targetUnit];
  // Divide by the integral scale when possible. Fractional tuples such as 1.001s need decimal multiplication.
  const result =
    from === to
      ? value
      : from < to
      ? value / (to / from)
      : Number.isInteger(value)
      ? value * (from / to)
      : new BigNumber(value).times(from / to).toNumber();
  return targetUnit === 'ms' ? result : fmt(result);
}

/**
 * Left-pad a number with zeroes until it reaches the requested display width.
 *
 * @param num - Number to format.
 * @param size - Minimum string width.
 * @returns Zero-filled number string, or the original number string when it is already long enough.
 */
export function preZeroFill(num: number, size: number): string {
  if (num >= Math.pow(10, size)) {
    return num.toString();
  } else {
    let str = Array(size + 1).join('0') + num;
    return str.slice(str.length - size);
  }
}

/**
 * Format elapsed seconds as a ranklist time string.
 *
 * @param second - Elapsed seconds.
 * @param options - Formatting options.
 * @param options.fillHour - Pad the hour field to two digits.
 * @param options.showDay - Show a leading day count when the duration is at least one day.
 * @returns Time string in `H:mm:ss`/`HH:mm:ss` form, optionally prefixed with `nD `; returns `--` for negative input.
 */
export function secToTimeStr(second: number, options: { fillHour?: boolean; showDay?: boolean } = {}): string {
  if (second < 0) {
    return '--';
  }
  let sec = second;
  let d = 0;
  const { fillHour = false, showDay = false } = options;
  if (showDay) {
    d = Math.floor(sec / 86400);
    sec %= 86400;
  }
  let h = Math.floor(sec / 3600);
  sec %= 3600;
  let m = Math.floor(sec / 60);
  sec %= 60;
  let s = Math.floor(sec);
  let dayStr = '';
  if (showDay && d >= 1) {
    dayStr = d + 'D ';
  }
  return dayStr + (fillHour ? preZeroFill(h, 2) : `${h}`) + ':' + preZeroFill(m, 2) + ':' + preZeroFill(s, 2);
}

/**
 * Convert a zero-based numeric problem index to an alphabetic problem alias.
 *
 * @param number - Numeric index, or a numeric string.
 * @returns Alphabetic alias such as `A`, `Z`, `AA`, or `AC`.
 * @example
 * numberToAlphabet(0) // 'A'
 * numberToAlphabet(25) // 'Z'
 * numberToAlphabet(26) // 'AA'
 * numberToAlphabet(28) // 'AC'
 */
export function numberToAlphabet(number: number | string): string {
  let n = ~~number;
  const radix = 26;
  let cnt = 1;
  let p = radix;
  while (n >= p) {
    n -= p;
    cnt++;
    p *= radix;
  }
  let res = [];
  for (; cnt > 0; cnt--) {
    res.push(String.fromCharCode((n % radix) + 65));
    n = Math.trunc(n / radix);
  }
  return res.reverse().join('');
}

/**
 * Convert an alphabetic problem alias to a zero-based numeric index.
 *
 * @param alphabet - Alphabetic alias.
 * @returns Zero-based index, or `-1` for empty/non-string input.
 * @example
 * alphabetToNumber('A') // 0
 * alphabetToNumber('Z') // 25
 * alphabetToNumber('AA') // 26
 * alphabetToNumber('AC') // 28
 */
export function alphabetToNumber(alphabet: string): number {
  if (typeof alphabet !== 'string' || !alphabet.length) {
    return -1;
  }
  const chars = `${alphabet}`.toUpperCase().split('').reverse();
  const radix = 26;
  let p = 1;
  let res = -1;
  chars.forEach((ch) => {
    res += (ch.charCodeAt(0) - 65) * p + p;
    p *= radix;
  });
  return res;
}
