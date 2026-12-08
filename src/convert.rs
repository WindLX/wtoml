//! Convert TOML values and Python objects, including dates, times, and `None` markers.

use pyo3::IntoPyObjectExt;
use pyo3::exceptions::{PyTypeError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::{
    PyBool, PyByteArray, PyBytes, PyDict, PyFloat, PyInt, PyList, PyMapping, PySequence, PyString,
};
use toml::value::{Datetime, Offset};
use toml::{Table, Value};

/// Convert TOML `table` to a dict in interpreter `py`, applying `none_value` recursively.
pub(crate) fn toml_table_to_py<'py>(
    py: Python<'py>,
    table: Table,
    none_value: Option<&str>,
) -> PyResult<Bound<'py, PyDict>> {
    let dict = PyDict::new(py);
    for (key, value) in table {
        dict.set_item(key, toml_value_to_py(py, value, none_value)?)?;
    }
    Ok(dict)
}

/// Return the Python equivalent of TOML `value` in interpreter `py`.
/// Replace occurrences of `none_value` with `None`, or keep all strings if absent.
fn toml_value_to_py<'py>(
    py: Python<'py>,
    value: Value,
    none_value: Option<&str>,
) -> PyResult<Bound<'py, PyAny>> {
    match value {
        Value::String(value) if none_value == Some(value.as_str()) => Ok(py.None().into_bound(py)),
        Value::String(value) => value.into_bound_py_any(py),
        Value::Integer(value) => value.into_bound_py_any(py),
        Value::Float(value) => value.into_bound_py_any(py),
        Value::Boolean(value) => value.into_bound_py_any(py),
        Value::Array(values) => {
            let list = PyList::empty(py);
            for value in values {
                list.append(toml_value_to_py(py, value, none_value)?)?;
            }
            Ok(list.into_any())
        }
        Value::Table(table) => Ok(toml_table_to_py(py, table, none_value)?.into_any()),
        Value::Datetime(value) => datetime_to_py(py, value),
    }
}

/// Construct a standard-library date, time, or datetime for `value` in interpreter `py`.
/// Use Python APIs for abi3-py39 and truncate submicrosecond precision.
fn datetime_to_py(py: Python<'_>, value: Datetime) -> PyResult<Bound<'_, PyAny>> {
    let module = py.import("datetime")?;
    match (value.date, value.time) {
        (Some(date), Some(time)) => {
            let tz = match value.offset {
                Some(Offset::Z) => module.getattr("timezone")?.getattr("utc")?,
                Some(Offset::Custom { minutes }) => {
                    let delta = module
                        .getattr("timedelta")?
                        .call1((0, i32::from(minutes) * 60))?;
                    module.getattr("timezone")?.call1((delta,))?
                }
                None => py.None().into_bound(py),
            };
            module.getattr("datetime")?.call1((
                date.year,
                date.month,
                date.day,
                time.hour,
                time.minute,
                time.second.unwrap_or(0),
                time.nanosecond.unwrap_or(0) / 1_000,
                tz,
            ))
        }
        (Some(date), None) => module
            .getattr("date")?
            .call1((date.year, date.month, date.day)),
        (None, Some(time)) => module.getattr("time")?.call1((
            time.hour,
            time.minute,
            time.second.unwrap_or(0),
            time.nanosecond.unwrap_or(0) / 1_000,
        )),
        (None, None) => unreachable!("a TOML datetime has a date or time"),
    }
}

/// Return a TOML table from Python mapping `obj` with string keys.
/// Omit `None` entries unless `none_value` provides a replacement string.
pub(crate) fn py_table_to_toml(
    obj: &Bound<'_, PyMapping>,
    none_value: Option<&str>,
) -> PyResult<Table> {
    let mut table = Table::new();
    for item in obj.items()? {
        let (key, value): (String, Bound<'_, PyAny>) = item.extract()?;
        if value.is_none() && none_value.is_none() {
            continue;
        }
        table.insert(key, py_value_to_toml(&value, none_value)?);
    }
    Ok(table)
}

/// Recursively convert `obj` to TOML; an array item of `None` requires `none_value`.
/// Raise `TypeError` for unsupported Python types and `ValueError` for unrepresentable values.
fn py_value_to_toml(obj: &Bound<'_, PyAny>, none_value: Option<&str>) -> PyResult<Value> {
    // Match scalars first: bool subclasses int, and strings are sequences.
    if obj.is_none() {
        return none_value
            .map(|marker| Value::String(marker.into()))
            .ok_or_else(|| PyValueError::new_err("An array containing None requires none_value"));
    }
    if obj.is_instance_of::<PyBool>() {
        return Ok(Value::Boolean(obj.extract()?));
    }
    if obj.is_instance_of::<PyInt>() {
        let int = obj.extract::<i64>().map_err(|_| {
            PyValueError::new_err("Integer is outside the TOML signed 64-bit range")
        })?;
        return Ok(Value::Integer(int));
    }
    if obj.is_instance_of::<PyFloat>() {
        return Ok(Value::Float(obj.extract()?));
    }
    if obj.is_instance_of::<PyString>() {
        return Ok(Value::String(obj.extract()?));
    }
    if obj.is_instance_of::<PyBytes>() || obj.is_instance_of::<PyByteArray>() {
        return Err(PyTypeError::new_err(
            "TOML does not support bytes or bytearray",
        ));
    }
    if let Ok(mapping) = obj.cast::<PyMapping>() {
        return Ok(Value::Table(py_table_to_toml(mapping, none_value)?));
    }
    if let Ok(sequence) = obj.cast::<PySequence>() {
        let values = sequence
            .try_iter()?
            .map(|item| py_value_to_toml(&item?, none_value))
            .collect::<PyResult<Vec<_>>>()?;
        return Ok(Value::Array(values));
    }

    // Match datetime before its date base class, then use the standard ISO representation.
    let module = obj.py().import("datetime")?;
    for name in ["datetime", "date", "time"] {
        let class = module.getattr(name)?;
        if obj.is_instance(&class)? {
            let iso = class
                .call_method1("isoformat", (obj,))?
                .extract::<String>()?;
            let value = iso.parse::<Datetime>().map_err(|err| {
                PyValueError::new_err(format!("TOML cannot represent date or time {iso:?}: {err}"))
            })?;
            return Ok(Value::Datetime(value));
        }
    }

    Err(PyTypeError::new_err(format!(
        "TOML does not support Python type {}",
        obj.get_type().name()?
    )))
}
