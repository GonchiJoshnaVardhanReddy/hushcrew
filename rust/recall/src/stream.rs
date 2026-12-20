//! Streaming HTTP event framing. The MCP SDK still interprets field values and JSON-RPC.
use memchr::{memchr_iter, memrchr_iter};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::PyBytes;

const MAX_BYTES: usize = 2 * 1024 * 1024;
const BOM: &[u8] = b"\xef\xbb\xbf";

#[pyclass(module = "hushcrew_recall")]
#[derive(Default)]
pub struct McpEvents {
    pending: Vec<u8>,
    received: usize,
    after_cr: bool,
    started: bool,
}

impl McpEvents {
    // A CR ends the line immediately, even if its optional LF arrives later.
    fn append(&mut self, chunk: &[u8]) {
        if chunk.is_empty() {
            return;
        }
        let mut start = usize::from(self.after_cr && chunk[0] == b'\n');
        self.after_cr = chunk.last() == Some(&b'\r');
        for pos in memchr_iter(b'\r', chunk) {
            self.pending.extend_from_slice(&chunk[start..pos]);
            self.pending.push(b'\n');
            start = pos + 1 + usize::from(chunk.get(pos + 1) == Some(&b'\n'));
        }
        self.pending.extend_from_slice(&chunk[start..]);
    }

    fn push(&mut self, chunk: &[u8]) -> Result<usize, &'static str> {
        if chunk.len() > MAX_BYTES - self.received {
            return Err("MCP stream too large");
        }
        self.received += chunk.len();
        // Only a new LF can finish an event. Check its predecessor in the full
        // buffer so a split separator works without rescanning old text.
        let start = self.pending.len();
        self.append(chunk);
        let end = memrchr_iter(b'\n', &self.pending[start..])
            .map(|offset| start + offset)
            .find(|&i| i == 0 || self.pending[i - 1] == b'\n')
            .map_or(0, |i| i + 1);
        if end == 0 {
            return Ok(0);
        }
        let block = &self.pending[..end];
        if std::str::from_utf8(block).is_err() || memchr::memchr(0, block).is_some() {
            return Err("Invalid MCP event data");
        }
        Ok(end)
    }

    fn take<T>(&mut self, end: usize, copy: impl FnOnce(&[u8]) -> T) -> T {
        let mut block = &self.pending[..end];
        if end > 0 && !self.started {
            self.started = true;
            block = block.strip_prefix(BOM).unwrap_or(block);
        }
        let value = copy(block);
        if end > 0 {
            self.pending.drain(..end);
        }
        value
    }
}

#[pymethods]
impl McpEvents {
    #[new]
    fn new() -> Self {
        Self::default()
    }

    fn feed<'py>(&mut self, py: Python<'py>, chunk: &[u8]) -> PyResult<Bound<'py, PyBytes>> {
        let end = self.push(chunk).map_err(PyValueError::new_err)?;
        Ok(self.take(end, |block| PyBytes::new(py, block)))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn feed(state: &mut McpEvents, data: &[u8]) -> Vec<u8> {
        let end = state.push(data).unwrap();
        state.take(end, |block| block.to_vec())
    }

    #[test]
    fn all_splits_preserve_events_and_withhold_incomplete_tail() {
        let wire = "\u{feff}: ping\r\nid: 1\rdata: café🦀\r\n\r\ndata: 2\r\rdata: 3\n";
        let expected = ": ping\nid: 1\ndata: café🦀\n\ndata: 2\n\n";
        for i in 0..=wire.len() {
            let mut state = McpEvents::new();
            let mut output = feed(&mut state, &wire.as_bytes()[..i]);
            output.extend(feed(&mut state, &[]));
            output.extend(feed(&mut state, &wire.as_bytes()[i..]));
            assert_eq!(output, expected.as_bytes());
            assert_eq!(state.pending, b"data: 3\n");
        }
    }

    #[test]
    fn boundary_and_limit_include_every_byte() {
        let mut state = McpEvents::new();
        assert!(feed(&mut state, b"data: 1\r").is_empty());
        assert_eq!(feed(&mut state, b"\n\r"), b"data: 1\n\n");
        assert!(feed(&mut state, b"\n").is_empty());
        let remaining = MAX_BYTES - state.received;
        assert!(feed(&mut state, &vec![b'x'; remaining]).is_empty());
        assert!(state.push(b"x").is_err());
    }

    #[test]
    fn invalid_text_in_a_complete_block_is_rejected() {
        for wire in [b"data: \xff\n\n", b"data: \0\n\n"] {
            assert!(McpEvents::new().push(wire).is_err());
        }
    }
}
