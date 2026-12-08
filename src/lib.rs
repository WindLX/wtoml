//! Rust core for TOML parsing, serialization, and header directives.

use pyo3::prelude::*;

mod convert;
mod directives;

/// The `wtoml._core` extension exposes the raw TOML APIs.
#[pymodule]
mod _core {
    use crate::{convert, directives};
    use pyo3::exceptions::PyValueError;
    use pyo3::prelude::*;
    use pyo3::types::{PyDict, PyMapping};
    use toml::Table;

    /// Parsed body, raw macro table, and script paths in declaration order.
    type RawDocument<'py> = (Bound<'py, PyDict>, Bound<'py, PyDict>, Vec<String>);

    /// Parse TOML `text` in interpreter `py` and extract header declarations.
    /// The optional `none_value` string is converted to `None` recursively.
    ///
    /// Return `(body, macros, script_paths)` without evaluating templates or loading scripts.
    /// Invalid TOML or header directives raise `ValueError`.
    #[pyfunction]
    #[pyo3(signature = (text, none_value = None))]
    fn parse_raw<'py>(
        py: Python<'py>,
        text: &str,
        none_value: Option<&str>,
    ) -> PyResult<RawDocument<'py>> {
        let directives = directives::extract_directives(text)
            .map_err(|err| PyValueError::new_err(err.to_string()))?;
        let data = text
            .parse::<Table>()
            .map_err(|err| PyValueError::new_err(err.to_string()))?;
        Ok((
            convert::toml_table_to_py(py, data, none_value)?,
            convert::toml_table_to_py(py, directives.macros, none_value)?,
            directives.script_paths,
        ))
    }

    /// Serialize Python mapping `obj` to TOML text. Use `pretty` to indent arrays.
    /// The optional `none_value` replaces `None` with that string. Without it, omit table
    /// entries set to `None` and raise `ValueError` for `None` in arrays. Unsupported types raise `TypeError`.
    #[pyfunction]
    #[pyo3(signature = (obj, pretty = false, none_value = None))]
    fn dumps_raw(
        obj: &Bound<'_, PyMapping>,
        pretty: bool,
        none_value: Option<&str>,
    ) -> PyResult<String> {
        let table = convert::py_table_to_toml(obj, none_value)?;
        let text = if pretty {
            toml::to_string_pretty(&table)
        } else {
            toml::to_string(&table)
        };
        text.map_err(|err| PyValueError::new_err(err.to_string()))
    }
}
