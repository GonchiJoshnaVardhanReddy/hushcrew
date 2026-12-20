//! Sparse lexical scoring. The caller filters candidates and supplies the vocabulary.
use pyo3::{exceptions::PyValueError, prelude::*, types::PyDict};
use std::collections::{BTreeMap, HashMap, HashSet};

const MAX_BATCH: usize = 64;
const MAX_QUERY: usize = 32_768;
const MAX_ITEM: usize = 2_048;

// A posting uses one bit per eligible row. The caller owns the encrypted cache.
type Index = (Vec<usize>, BTreeMap<String, u64>);

fn similarity(count: usize, query: usize, width: usize) -> (usize, f64) {
    let score = if count == 0 {
        0.0
    } else {
        count as f64 / ((query * width) as f64).sqrt()
    };
    (count, score)
}

fn valid(rows: &[String]) -> bool {
    rows.len() <= MAX_BATCH && rows.iter().all(|s| s.len() <= MAX_ITEM && s.is_ascii())
}

/// Canonical terms and stop words only. Never stores queries, notes or case IDs.
#[pyclass(frozen, module = "hushcrew_recall")]
pub struct Lexicon {
    terms: HashMap<String, String>,
}

impl Lexicon {
    fn vector<'a>(&'a self, text: &'a str) -> HashSet<&'a str> {
        text.split(|ch: char| !ch.is_ascii_alphanumeric() && ch != '_')
            .filter(|word| word.len() >= 3)
            .map(|word| self.terms.get(word).map_or(word, String::as_str))
            .filter(|term| !term.is_empty())
            .collect()
    }

    fn compare(&self, query: &str, rows: &[String]) -> Vec<(usize, f64)> {
        let query = self.vector(query);
        rows.iter()
            .map(|text| {
                let row = self.vector(text);
                let count = query.intersection(&row).count();
                similarity(count, query.len(), row.len())
            })
            .collect()
    }

    fn build(&self, rows: &mut [String]) -> Index {
        let mut widths = Vec::with_capacity(rows.len());
        let mut terms = BTreeMap::new();
        for (position, text) in rows.iter_mut().enumerate() {
            text.make_ascii_lowercase();
            let row = self.vector(text);
            widths.push(row.len());
            for term in row {
                *terms.entry(term.to_owned()).or_default() |= 1_u64 << position;
            }
        }
        (widths, terms)
    }
}

#[pymethods]
impl Lexicon {
    #[new]
    fn new(terms: HashMap<String, String>) -> Self {
        Self { terms }
    }

    fn scores(
        &self,
        py: Python<'_>,
        mut query: String,
        mut rows: Vec<String>,
    ) -> PyResult<Vec<(usize, f64)>> {
        // Only ASCII has the same token boundaries and case folding on every Python version.
        if query.len() > MAX_QUERY || !query.is_ascii() || !valid(&rows) {
            return Err(PyValueError::new_err("Invalid lexical batch"));
        }
        Ok(py.detach(|| {
            query.make_ascii_lowercase();
            rows.iter_mut().for_each(|s| s.make_ascii_lowercase());
            self.compare(&query, &rows)
        }))
    }

    fn index(&self, py: Python<'_>, mut rows: Vec<String>) -> PyResult<Index> {
        if !valid(&rows) {
            return Err(PyValueError::new_err("Invalid lexical batch"));
        }
        Ok(py.detach(|| self.build(&mut rows)))
    }

    fn indexed_scores(
        &self,
        mut query: String,
        widths: Vec<usize>,
        terms: &Bound<'_, PyDict>,
    ) -> PyResult<Vec<(usize, f64)>> {
        if query.len() > MAX_QUERY
            || !query.is_ascii()
            || widths.len() > MAX_BATCH
            || widths.iter().any(|&width| width > MAX_ITEM)
        {
            return Err(PyValueError::new_err("Invalid lexical index"));
        }
        query.make_ascii_lowercase();
        let query = self.vector(&query);
        let mut counts = [0_usize; MAX_BATCH];
        // Touch only matching postings. Copying the full Python dict defeats the index.
        for term in &query {
            if let Some(value) = terms.get_item(*term)? {
                let mut mask = value.extract::<u64>()?;
                if mask == 0 || (widths.len() < MAX_BATCH && mask >> widths.len() != 0) {
                    return Err(PyValueError::new_err("Invalid posting"));
                }
                while mask != 0 {
                    counts[mask.trailing_zeros() as usize] += 1;
                    mask &= mask - 1;
                }
            }
        }
        widths
            .into_iter()
            .zip(counts)
            .map(|(width, count)| {
                if count > width {
                    return Err(PyValueError::new_err("Invalid term count"));
                }
                Ok(similarity(count, query.len(), width))
            })
            .collect()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn terms_are_distinct_and_aliases_collapse() {
        let vocab = Lexicon::new(HashMap::from([
            ("the".into(), String::new()),
            ("vendor".into(), "supplier".into()),
        ]));
        let rows = ["supplier supplier the".into(), "x_1".into(), "a b".into()];
        let output = vocab.compare("vendor supplier x_1", &rows);
        assert_eq!(output[0], (1, 1.0 / 2.0_f64.sqrt()));
        assert_eq!(output[0], output[1]);
        assert_eq!(output[2], (0, 0.0));
        assert_eq!(vocab.compare("the", &rows), vec![(0, 0.0); 3]);
    }

    #[test]
    fn postings_cover_first_and_last_rows_once() {
        let vocab = Lexicon::new(HashMap::from([
            ("vendor".into(), "supplier".into()),
            ("the".into(), String::new()),
        ]));
        let mut rows = vec!["the".to_string(); MAX_BATCH];
        rows[0] = "Supplier vendor".into();
        rows[63] = "VENDOR approval".into();
        let (widths, terms) = vocab.build(&mut rows);
        assert_eq!(widths[0], 1);
        assert_eq!(widths[1], 0);
        assert_eq!(widths[63], 2);
        assert_eq!(terms["supplier"], 1 | (1_u64 << 63));
        assert_eq!(terms.len(), 2);
        assert!(valid(&rows));
        rows.push(String::new());
        assert!(!valid(&rows));
    }
}
