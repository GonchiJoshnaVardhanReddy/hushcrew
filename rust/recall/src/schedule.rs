//! Deadline ordering for local review batches. No identifiers, case text or grants.
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::{PyList, PyString, PyTuple};

const LIMIT: usize = 4096;
type Ranking = (Vec<(f64, usize)>, Option<f64>);

fn digits(s: &[u8]) -> Option<i64> {
    s.iter().try_fold(0, |n, &b| {
        b.is_ascii_digit().then(|| n * 10 + i64::from(b - b'0'))
    })
}

// Only the exact UTC seconds format emitted by domain.now(). The caller uses
// datetime.fromisoformat for the entire batch if a legacy format is present.
fn utc_seconds(s: &[u8]) -> Option<i64> {
    if s.len() != 25
        || s[4] != b'-'
        || s[7] != b'-'
        || s[10] != b'T'
        || s[13] != b':'
        || s[16] != b':'
        || &s[19..] != b"+00:00"
    {
        return None;
    }
    let year = digits(&s[..4])?;
    let month = digits(&s[5..7])? as usize;
    let day = digits(&s[8..10])?;
    let hour = digits(&s[11..13])?;
    let minute = digits(&s[14..16])?;
    let second = digits(&s[17..19])?;
    if year == 0 || month == 0 || month > 12 || hour > 23 || minute > 59 || second > 59 {
        return None;
    }

    let leap = year % 4 == 0 && (year % 100 != 0 || year % 400 == 0);
    let mut lengths = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
    if leap {
        lengths[1] = 29;
    }
    if day == 0 || day > lengths[month - 1] {
        return None;
    }
    // Days in complete Gregorian years, relative to 1970-01-01.
    let y = year - 1;
    let prior = 365 * y + y / 4 - y / 100 + y / 400 - 719_162;
    let days = prior + lengths[..month - 1].iter().sum::<i64>() + day - 1;
    Some(days * 86400 + hour * 3600 + minute * 60 + second)
}

#[pyfunction]
pub fn rank_deadlines(rows: &Bound<'_, PyList>) -> PyResult<Ranking> {
    if rows.len() > LIMIT {
        return Err(PyValueError::new_err("Too many review times"));
    }
    let mut order = Vec::with_capacity(rows.len());
    let mut oldest = None;
    for (i, item) in rows.iter().enumerate() {
        let pair = item.cast::<PyTuple>()?;
        if pair.len() != 2 {
            return Err(PyValueError::new_err("Expected receipt time and minutes"));
        }
        let stamp = pair.get_item(0)?;
        let text = stamp.cast::<PyString>()?.to_str()?;
        let received = utc_seconds(text.as_bytes())
            .ok_or_else(|| PyValueError::new_err("Expected UTC seconds"))?;
        let minutes = pair.get_item(1)?.extract::<u16>()?;
        let due = received + i64::from(minutes) * 60;
        order.push((due as f64, i));
        oldest = Some(oldest.map_or(received, |t: i64| t.min(received)));
    }
    // Stable ties preserve the caller's order, including retry before new intake.
    order.sort_by(|a, b| a.0.total_cmp(&b.0));
    Ok((order, oldest.map(|t| t as f64)))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn epoch_and_leap_days() {
        assert_eq!(utc_seconds(b"1970-01-01T00:00:00+00:00"), Some(0));
        assert_eq!(utc_seconds(b"1969-12-31T23:59:59+00:00"), Some(-1));
        assert_eq!(utc_seconds(b"2000-02-29T00:00:00+00:00"), Some(951782400));
        assert_eq!(utc_seconds(b"2100-03-01T00:00:00+00:00"), Some(4107542400));
    }

    #[test]
    fn rejects_invalid_and_noncanonical_times() {
        for t in [
            "0000-01-01T00:00:00+00:00",
            "2027-13-01T00:00:00+00:00",
            "2100-02-29T00:00:00+00:00",
            "2026-02-29T00:00:00+00:00",
            "2026-04-31T23:59:59+00:00",
            "2026-01-01T00:60:00+00:00",
            "2026-01-01T00:00:60+00:00",
            "2026-01-01T24:00:00+00:00",
            "2026-01-01T00:00:00+05:30",
            "2026-01-01T00:00:00Z",
            "2026-01-01T00:00:0X+00:00",
            "",
        ] {
            assert_eq!(utc_seconds(t.as_bytes()), None);
        }
    }
}
