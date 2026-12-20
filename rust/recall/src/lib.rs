//! Bounded local data processing. No workspace access, tools or network I/O.
mod lexical;
mod resource;
mod schedule;
mod stream;

use pyo3::{exceptions::PyValueError, prelude::*};
use serde::de::{self, Deserialize, Deserializer, SeqAccess, Visitor};
use std::{fmt, marker::PhantomData};

const MAX_ROWS: usize = 65; // one question and up to 64 notes
const MAX_WIDTH: usize = 8192;

// Enforce the shape while parsing so a malformed response can't allocate an
// unbounded number of vectors before the length checks.
struct Bounded<T, const LIMIT: usize>(Vec<T>);

impl<'de, T: Deserialize<'de>, const LIMIT: usize> Deserialize<'de> for Bounded<T, LIMIT> {
    fn deserialize<D: Deserializer<'de>>(d: D) -> Result<Self, D::Error> {
        struct Array<T, const N: usize>(PhantomData<T>);

        impl<'de, T: Deserialize<'de>, const N: usize> Visitor<'de> for Array<T, N> {
            type Value = Bounded<T, N>;

            fn expecting(&self, fmt: &mut fmt::Formatter) -> fmt::Result {
                fmt.write_str("a bounded array")
            }

            fn visit_seq<A: SeqAccess<'de>>(self, mut seq: A) -> Result<Self::Value, A::Error> {
                let mut items = Vec::new();
                while let Some(value) = seq.next_element()? {
                    if items.len() == N {
                        return Err(de::Error::custom("array too long"));
                    }
                    items.push(value);
                }
                Ok(Bounded(items))
            }
        }
        d.deserialize_seq(Array::<T, LIMIT>(PhantomData))
    }
}

#[derive(serde::Deserialize)]
struct Batch {
    embeddings: Bounded<Bounded<f64, MAX_WIDTH>, MAX_ROWS>,
}

fn normalize(row: &mut [f64]) -> Option<()> {
    // Scale first so a finite vector can contain large or very small values.
    let scale = row.iter().fold(0.0_f64, |m, x| m.max(x.abs()));
    if scale == 0.0 || !scale.is_finite() {
        return None;
    }
    let length = row.iter().map(|x| (x / scale).powi(2)).sum::<f64>().sqrt();
    if !(length * scale).is_finite() {
        return None;
    }
    for x in row {
        *x = (*x / scale) / length;
    }
    Some(())
}

fn scores(body: &[u8], count: usize) -> Option<Vec<f64>> {
    // serde also accepts positional structs. Only a JSON object is valid here.
    if !(1..MAX_ROWS).contains(&count)
        || body.iter().find(|b| !b.is_ascii_whitespace()) != Some(&b'{')
    {
        return None;
    }
    let mut rows = serde_json::from_slice::<Batch>(body).ok()?.embeddings.0;
    if rows.len() != count + 1 {
        return None;
    }
    let (query, notes) = rows.split_first_mut()?;
    normalize(&mut query.0)?;
    let mut output = Vec::with_capacity(count);
    for note in notes {
        if note.0.len() != query.0.len() {
            return None;
        }
        normalize(&mut note.0)?;
        let dot: f64 = query.0.iter().zip(&note.0).map(|(x, y)| x * y).sum();
        output.push(dot.clamp(-1.0, 1.0));
    }
    Some(output)
}

#[pyfunction]
fn cosine_scores(py: Python<'_>, body: &[u8], count: usize) -> PyResult<Vec<f64>> {
    py.detach(|| scores(body, count))
        .ok_or_else(|| PyValueError::new_err("Invalid embedding response"))
}

#[pymodule]
fn hushcrew_recall(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_class::<lexical::Lexicon>()?;
    module.add_class::<stream::McpEvents>()?;
    module.add_function(wrap_pyfunction!(schedule::rank_deadlines, module)?)?;
    module.add_function(wrap_pyfunction!(resource::resource_text, module)?)?;
    module.add_function(wrap_pyfunction!(cosine_scores, module)?)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn order_and_extremes() {
        let body = br#"{"model":"local","embeddings":[[1e300,0],[0,2],[-1,0],[1e-300,0]]}"#;
        assert_eq!(scores(body, 3), Some(vec![0.0, -1.0, 1.0]));
        assert_eq!(scores(body, 2), None);
        assert_eq!(scores(body, usize::MAX), None);
    }

    #[test]
    fn invalid_batches_drop_all_results() {
        for body in [
            "",
            "{}",
            "[[[1],[1]]]",
            r#"{"embeddings":[[],[]]}"#,
            r#"{"embeddings":[[1],[1,2]]}"#,
            r#"{"embeddings":[[1],[true]]}"#,
            r#"{"embeddings":[[1],[1e500]]}"#,
            r#"{"embeddings":[[1],[0]]}"#,
            r#"{"embeddings":[[1],[1]],"embeddings":[[1],[2]]}"#,
        ] {
            assert_eq!(scores(body.as_bytes(), 1), None);
        }
    }

    #[test]
    fn limits_are_inclusive() {
        let batch = |rows, width| {
            serde_json::to_vec(&serde_json::json!({
                "embeddings": vec![vec![1; width]; rows]
            }))
            .unwrap()
        };
        assert!(scores(&batch(65, 1), 64).is_some());
        assert!(scores(&batch(2, 8192), 1).is_some());
        assert!(scores(&batch(66, 1), 64).is_none());
        assert!(scores(&batch(2, 8193), 1).is_none());
    }
}
