//! Sparse lexical scoring. The caller filters candidates and supplies the vocabulary.
use pyo3::{exceptions::PyValueError, prelude::*};
use std::collections::{HashMap, HashSet};

const MAX_BATCH: usize = 64;
const MAX_QUERY: usize = 32_768;
const MAX_ITEM: usize = 2_048;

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
                let score = if count == 0 {
                    0.0
                } else {
                    count as f64 / ((query.len() * row.len()) as f64).sqrt()
                };
                (count, score)
            })
            .collect()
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
        if query.len() > MAX_QUERY
            || !query.is_ascii()
            || rows.len() > MAX_BATCH
            || rows.iter().any(|s| s.len() > MAX_ITEM || !s.is_ascii())
        {
            return Err(PyValueError::new_err("Invalid lexical batch"));
        }
        Ok(py.detach(|| {
            query.make_ascii_lowercase();
            rows.iter_mut().for_each(|s| s.make_ascii_lowercase());
            self.compare(&query, &rows)
        }))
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
}
