use std::borrow::Cow;

/// Borrow normal keystrokes, composition updates and LF documents. For fields
/// keep one space per separator so UTF-16 offsets stay valid during composition.
pub(super) fn normalize(value: &str, multiline: bool) -> Cow<'_, str> {
    if !multiline {
        let separator = |b| matches!(b, b'\r' | b'\n' | b'\t');
        let Some(first) = value.bytes().position(separator) else {
            return Cow::Borrowed(value);
        };
        let mut bytes = value.as_bytes().to_vec();
        for b in &mut bytes[first..] {
            if separator(*b) {
                *b = b' ';
            }
        }
        return Cow::Owned(String::from_utf8(bytes).expect("only ASCII separators changed"));
    }
    let Some((head, mut tail)) = value.split_once('\r') else {
        return Cow::Borrowed(value);
    };
    let mut result = String::with_capacity(value.len());
    result.push_str(head);
    loop {
        result.push('\n');
        tail = tail.strip_prefix('\n').unwrap_or(tail);
        let Some((line, rest)) = tail.split_once('\r') else {
            result.push_str(tail);
            return Cow::Owned(result);
        };
        result.push_str(line);
        tail = rest;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn already_valid_input_needs_no_temporary_string() {
        for value in ["", "x", "Cafe\u{301}", "日本語 🌊"] {
            for multiline in [false, true] {
                assert!(matches!(normalize(value, multiline), Cow::Borrowed(_)));
            }
        }
        assert!(matches!(normalize("a\n\tb", true), Cow::Borrowed(_)));
    }

    #[test]
    fn mixed_line_endings_preserve_field_offsets_and_document_paragraphs() {
        for left in ["", "🌊", "\r", "\n", "\r\n", "\r\r", "\t"] {
            for right in ["", "🌊", "\r", "\n", "\r\n", "\n\r", "\t"] {
                let value = format!("{left}{right}");
                let field = normalize(&value, false);
                assert_eq!(field, value.replace(['\r', '\n', '\t'], " "));
                assert_eq!(field.encode_utf16().count(), value.encode_utf16().count());
                assert_eq!(
                    normalize(&value, true),
                    value.replace("\r\n", "\n").replace('\r', "\n")
                );
            }
        }
    }
}
