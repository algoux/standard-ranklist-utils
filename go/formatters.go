package srkutils

import (
	"encoding/json"
	"fmt"
	"math"
	"math/big"
	"regexp"
	"strconv"
	"strings"
)

func numberValue(value any) float64 {
	switch v := value.(type) {
	case int:
		return float64(v)
	case int64:
		return float64(v)
	case float64:
		return v
	case float32:
		return float64(v)
	case json.Number:
		f, _ := v.Float64()
		return f
	default:
		f, _ := strconv.ParseFloat(fmt.Sprint(v), 64)
		return f
	}
}

func stringValue(value any) string {
	if value == nil {
		return ""
	}
	return fmt.Sprint(value)
}

func asSlice(value any) []any {
	switch v := value.(type) {
	case []any:
		return v
	case TimeDuration:
		return []any{v.Value, string(v.Unit)}
	case []float64:
		result := make([]any, len(v))
		for i, item := range v {
			result[i] = item
		}
		return result
	case []int:
		result := make([]any, len(v))
		for i, item := range v {
			result[i] = item
		}
		return result
	case []int64:
		result := make([]any, len(v))
		for i, item := range v {
			result[i] = item
		}
		return result
	case []map[string]any:
		result := make([]any, len(v))
		for i, item := range v {
			result[i] = item
		}
		return result
	case []string:
		result := make([]any, len(v))
		for i, item := range v {
			result[i] = item
		}
		return result
	case nil:
		return []any{}
	default:
		return []any{}
	}
}

func asMap(value any) map[string]any {
	if value == nil {
		return map[string]any{}
	}
	if typed, ok := value.(map[string]any); ok {
		return typed
	}
	return map[string]any{}
}

// Do not coerce strings or booleans to numbers: JavaScript's Number.isFinite
// rejects them, unlike the permissive conversion used by older helpers.
func finiteNumber(value any) (float64, bool) {
	var number float64
	switch v := value.(type) {
	case int:
		number = float64(v)
	case int8:
		number = float64(v)
	case int16:
		number = float64(v)
	case int32:
		number = float64(v)
	case int64:
		number = float64(v)
	case uint:
		number = float64(v)
	case uint8:
		number = float64(v)
	case uint16:
		number = float64(v)
	case uint32:
		number = float64(v)
	case uint64:
		number = float64(v)
	case float32:
		number = float64(v)
	case float64:
		number = v
	case json.Number:
		var err error
		number, err = v.Float64()
		if err != nil {
			return 0, false
		}
	default:
		return 0, false
	}
	return number, !math.IsNaN(number) && !math.IsInf(number, 0)
}

var unitNS = map[string]float64{
	"ns": 1, "us": 1e3, "ms": 1e6, "s": 1e9, "m": 60e9, "min": 60e9, "h": 3600e9, "d": 86400e9,
}

var durationRE = regexp.MustCompile("^(-?)([0-9]+):([0-5][0-9]):([0-5][0-9])(?:[.]([0-9]{1,9}))?$")

// ParseTimeDuration validates an SRK tuple or normalizes a signed H:MM:SS[.fraction] string.
func ParseTimeDuration(time any) (TimeDuration, error) {
	if text, ok := time.(string); ok {
		match := durationRE.FindStringSubmatch(text)
		if match == nil {
			return TimeDuration{}, fmt.Errorf("invalid source time duration %s", text)
		}
		group := (len(match[5]) + 2) / 3
		unit := [...]TimeUnit{TimeUnitSeconds, TimeUnitMilliseconds, TimeUnitMicroseconds, TimeUnitNanoseconds}[group]
		whole := numberValue(match[2])*3600 + numberValue(match[3])*60 + numberValue(match[4])
		fraction := match[5] + strings.Repeat("0", 3*group-len(match[5]))
		value := whole*math.Pow10(group*3) + numberValue(fraction)
		if math.IsInf(value, 0) {
			return TimeDuration{}, fmt.Errorf("invalid source time value %s", text)
		}
		if match[1] != "" && value != 0 {
			value = -value
		}
		return TimeDuration{Value: value, Unit: unit}, nil
	}
	raw := asSlice(time)
	if len(raw) != 2 {
		return TimeDuration{}, fmt.Errorf("invalid source time duration")
	}
	value, ok := finiteNumber(raw[0])
	if !ok {
		return TimeDuration{}, fmt.Errorf("invalid source time value %v", raw[0])
	}
	var unit TimeUnit
	switch u := raw[1].(type) {
	case string:
		unit = TimeUnit(u)
	case TimeUnit:
		unit = u
	}
	if _, ok := unitNS[string(unit)]; !ok {
		return TimeDuration{}, fmt.Errorf("invalid source time unit %v", raw[1])
	}
	return TimeDuration{Value: value, Unit: unit}, nil
}

func FormatTimeDurationChecked(time any, targetUnit string, fmtFn func(float64) float64) (float64, error) {
	parsed, err := ParseTimeDuration(time)
	if err != nil {
		return 0, err
	}
	if targetUnit == "" {
		targetUnit = "ms"
	}
	to, ok := unitNS[targetUnit]
	if !ok {
		return 0, fmt.Errorf("invalid target time unit %s", targetUnit)
	}
	from, value := unitNS[string(parsed.Unit)], parsed.Value
	if from < to {
		value /= to / from
	} else if from > to {
		if math.Trunc(value) == value {
			value *= from / to
		} else {
			// Avoid truncating an exact unit boundary such as 1.001s to 1000ms.
			value, _ = new(big.Rat).Mul(ratFromAny(value), big.NewRat(int64(from/to), 1)).Float64()
		}
	}
	if fmtFn != nil && targetUnit != "ms" {
		value = fmtFn(value)
	}
	return value, nil
}

func FormatTimeDuration(time any, targetUnit string, fmtFn func(float64) float64) float64 {
	value, err := FormatTimeDurationChecked(time, targetUnit, fmtFn)
	if err != nil {
		panic(err)
	}
	return value
}

func PreZeroFill(num int, size int) string {
	if float64(num) >= math.Pow(10, float64(size)) {
		return strconv.Itoa(num)
	}
	text := strings.Repeat("0", size) + strconv.Itoa(num)
	return text[len(text)-size:]
}

type SecToTimeStrOptions struct {
	FillHour bool
	ShowDay  bool
}

func SecToTimeStr(second float64, options SecToTimeStrOptions) string {
	if second < 0 {
		return "--"
	}
	sec := second
	days := 0
	if options.ShowDay {
		days = int(math.Floor(sec / 86400))
		sec = math.Mod(sec, 86400)
	}
	hours := int(math.Floor(sec / 3600))
	sec = math.Mod(sec, 3600)
	minutes := int(math.Floor(sec / 60))
	sec = math.Mod(sec, 60)
	seconds := int(math.Floor(sec))
	dayText := ""
	if options.ShowDay && days >= 1 {
		dayText = fmt.Sprintf("%dD ", days)
	}
	hourText := strconv.Itoa(hours)
	if options.FillHour {
		hourText = PreZeroFill(hours, 2)
	}
	return fmt.Sprintf("%s%s:%s:%s", dayText, hourText, PreZeroFill(minutes, 2), PreZeroFill(seconds, 2))
}

func NumberToAlphabet(number any) string {
	n := int(math.Trunc(numberValue(number)))
	radix := 26
	count := 1
	power := radix
	for n >= power {
		n -= power
		count++
		power *= radix
	}
	result := []byte{}
	for ; count > 0; count-- {
		result = append(result, byte((n%radix)+65))
		n = int(math.Trunc(float64(n) / float64(radix)))
	}
	for i, j := 0, len(result)-1; i < j; i, j = i+1, j-1 {
		result[i], result[j] = result[j], result[i]
	}
	return string(result)
}

func AlphabetToNumber(alphabet string) int {
	if alphabet == "" {
		return -1
	}
	upper := strings.ToUpper(alphabet)
	radix := 26
	power := 1
	result := -1
	for i := len(upper) - 1; i >= 0; i-- {
		result += (int(upper[i])-65)*power + power
		power *= radix
	}
	return result
}
