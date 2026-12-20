//! Collect a bounded MCP text preview. The transport, URI and media checks stay in Python.
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::{PyList, PyString};

const PREVIEW: usize = 12_000;

struct Preview {
    text: String,
    remaining: usize,
    truncated: bool,
}

impl Preview {
    fn new() -> Self {
        Self {
            text: String::with_capacity(PREVIEW),
            remaining: PREVIEW,
            truncated: false,
        }
    }

    fn append(&mut self, part: &str) -> Result<(), &'static str> {
        // Check every part, even after the preview is full.
        if memchr::memchr(0, part.as_bytes()).is_some() {
            return Err("Invalid resource text");
        }
        if self.remaining == 0 {
            self.truncated |= !part.is_empty();
            return Ok(());
        }
        let bytes = self.remaining.min(part.len());
        if part.as_bytes()[..bytes].is_ascii() {
            self.text.push_str(&part[..bytes]);
            self.remaining -= bytes;
            self.truncated |= bytes < part.len();
        } else {
            let end = part
                .char_indices()
                .nth(self.remaining)
                .map_or(part.len(), |(i, _)| i);
            self.text.push_str(&part[..end]);
            self.remaining -= part[..end].chars().count();
            self.truncated |= end < part.len();
        }
        Ok(())
    }
}

#[pyfunction]
pub fn resource_text(parts: &Bound<'_, PyList>) -> PyResult<(String, bool)> {
    let mut output = Preview::new();
    for (index, item) in parts.iter().enumerate() {
        if index > 0 {
            output.append("\n").map_err(PyValueError::new_err)?;
        }
        let text = item.cast::<PyString>()?.to_str()?;
        output.append(text).map_err(PyValueError::new_err)?;
    }
    Ok((output.text, output.truncated))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn truncates_at_scalar_boundary_and_checks_discarded_text() {
        let mut p = Preview::new();
        p.append(&"é".repeat(PREVIEW - 1)).unwrap();
        p.append("🦀").unwrap();
        assert!(!p.truncated);
        p.append("").unwrap();
        assert!(!p.truncated);
        p.append("a").unwrap();
        assert!(p.truncated);
        assert_eq!(p.text.chars().count(), PREVIEW);
        assert!(p.text.ends_with('🦀'));
        assert!(p.append("ignored\0").is_err());
    }
}
