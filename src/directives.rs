//! Extract TOML header declarations line by line without modifying the source text.

use toml::Table;

/// Header declarations before template evaluation or script loading.
#[derive(Debug, Default)]
pub(crate) struct Directives {
    /// Macro names mapped to their raw TOML values.
    pub(crate) macros: Table,
    /// Script paths in declaration order.
    pub(crate) script_paths: Vec<String>,
}

/// A malformed or misplaced directive with a one-based line number.
#[derive(Debug, thiserror::Error)]
#[error("Line {line}: {reason}")]
pub(crate) struct DirectiveError {
    /// Line containing the directive in the original document.
    line: usize,
    /// Directive rule violation or TOML value error.
    reason: String,
}

/// Scan `text` and return its header declarations or the first directive error with its line number.
pub(crate) fn extract_directives(text: &str) -> Result<Directives, DirectiveError> {
    let mut directives = Directives::default();
    let mut in_body = false;
    // Ignore a leading UTF-8 BOM, as the TOML parser does.
    let text = text.strip_prefix('\u{feff}').unwrap_or(text);
    for (index, line) in text.lines().enumerate() {
        let line = line.trim_start();
        let Some(directive) = line.strip_prefix("#!") else {
            in_body |= !line.is_empty() && !line.starts_with('#');
            continue;
        };
        // Attach the original line number to syntax, placement, and value errors.
        let error = |reason: String| DirectiveError {
            line: index + 1,
            reason,
        };
        if in_body {
            return Err(error("Header directives must precede the TOML body".into()));
        }
        let (name, args) = directive
            .split_once(char::is_whitespace)
            .unwrap_or((directive, ""));
        match name {
            "define" => {
                let (ident, value) = args
                    .split_once('=')
                    .ok_or_else(|| error("Expected #!define <ident> = <toml_value>".into()))?;
                let ident = ident.trim();
                let mut bytes = ident.bytes();
                if !bytes
                    .next()
                    .is_some_and(|b| b.is_ascii_alphabetic() || b == b'_')
                    || !bytes.all(|b| b.is_ascii_alphanumeric() || b == b'_')
                {
                    return Err(error(format!("Invalid macro name: {ident:?}")));
                }
                if directives.macros.contains_key(ident) {
                    return Err(error(format!("Duplicate macro: {ident}")));
                }
                // Parse a single TOML assignment, preserving # in strings and allowing trailing comments.
                let mut assignment = format!("{ident} = {}", value.trim_start())
                    .parse::<Table>()
                    .map_err(|err| error(format!("Invalid TOML value for macro {ident}: {err}")))?;
                let value = assignment
                    .remove(ident)
                    .expect("a parsed single assignment contains the macro name");
                directives.macros.insert(ident.into(), value);
            }
            "script" => {
                let path = args.trim();
                let path = ['"', '\'']
                    .into_iter()
                    .find_map(|quote| path.strip_prefix(quote)?.strip_suffix(quote))
                    .unwrap_or(path);
                if path.is_empty() {
                    return Err(error("Script path must not be empty".into()));
                }
                directives.script_paths.push(path.into());
            }
            _ => return Err(error(format!("Unknown header directive: #!{name}"))),
        }
    }
    Ok(directives)
}

#[cfg(test)]
mod tests {
    //! Tests for header scanning, directive arguments, and source line numbers.

    use super::*;
    use toml::Value;

    /// Read typed values and ordered paths across comments, blank lines, and CRLF.
    #[test]
    fn extracts_header() {
        let text = concat!(
            "\u{feff} # ordinary comment\r\n\r\n",
            "  #!define _name1 = \"abc=def\" # trailing comment\r\n",
            "#!define data = { values = [1, true], day = 2026-12-07 }\r\n",
            "#!script \"dir/first file.py\"  \r\n",
            "#!script 'second.py'\r\n",
            "#!script third.py\r\n",
            "[section]\r\ntext = \"#!script not a directive\"\r\n# body comment\r\n",
        );
        let extracted = extract_directives(text).unwrap();
        assert_eq!(extracted.macros["_name1"].as_str(), Some("abc=def"));
        let data = extracted.macros["data"].as_table().unwrap();
        assert_eq!(
            data["values"].as_array().unwrap().as_slice(),
            &[Value::Integer(1), Value::Boolean(true)]
        );
        assert_eq!(data["day"].as_datetime().unwrap().to_string(), "2026-12-07");
        assert_eq!(
            extracted.script_paths,
            ["dir/first file.py", "second.py", "third.py"]
        );
        assert_eq!(
            text.parse::<Table>().unwrap()["section"]["text"].as_str(),
            Some("#!script not a directive")
        );
    }

    /// Accept a document without directives and a header without a body.
    #[test]
    fn accepts_missing_body_or_header() {
        let extracted = extract_directives("# ordinary comment\nfoo = 1\n").unwrap();
        assert!(extracted.macros.is_empty());
        assert!(extracted.script_paths.is_empty());
        assert_eq!(
            extract_directives("#!define foo = 1").unwrap().macros["foo"],
            Value::Integer(1)
        );
    }

    /// Reject invalid placement, names, arguments, and duplicates with source line numbers.
    #[test]
    fn rejects_invalid_directives_with_line_numbers() {
        for (text, line, reason) in [
            ("\u{feff}#!unknown something", 1, "Unknown header directive"),
            (
                "key = 1\n# body comment\n  #!script x.py",
                3,
                "must precede the TOML body",
            ),
            (
                "[section]\n\t#!define a = 1",
                2,
                "must precede the TOML body",
            ),
            (
                "key = \"\"\"\n  #!script x.py\n\"\"\"",
                2,
                "must precede the TOML body",
            ),
            ("\n#!unknown something", 2, "Unknown header directive"),
            ("#!defineX foo = 1", 1, "Unknown header directive"),
            ("#!define key", 1, "Expected"),
            ("#!define = 1", 1, "Invalid macro name"),
            ("#!define 2key = 1", 1, "Invalid macro name"),
            ("#!define dotted.key = 1", 1, "Invalid macro name"),
            ("#!define \u{540d} = 1", 1, "Invalid macro name"),
            ("#!define key = ", 1, "Invalid TOML value"),
            ("#!define key = bare", 1, "Invalid TOML value"),
            ("#!define key = 1 extra", 1, "Invalid TOML value"),
            ("#!define key = 1\n\n#!define key = 2", 3, "Duplicate macro"),
            ("#!script \t", 1, "Script path must not be empty"),
            ("#!script \"\"", 1, "Script path must not be empty"),
            ("#!script ''", 1, "Script path must not be empty"),
        ] {
            let error = extract_directives(text).unwrap_err();
            assert_eq!(error.line, line, "{text:?}");
            assert!(error.reason.contains(reason), "{text:?}: {error}");
            assert!(error.to_string().starts_with(&format!("Line {line}:")));
        }
    }
}
