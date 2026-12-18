use glassloom::{
    CheckState, GlassTextEditor, GlassTextFormattingCommand as Command, gpui::TextAlign,
};

// Explicit opt-in for the desktop replay. All ordinary launches keep edits in memory.
pub(super) fn report(e: &GlassTextEditor) {
    if let Some(path) = std::env::var_os("GLASS_QUILL_REPORT") {
        use std::fmt::Write;
        let r = e.selection_utf16();
        let mut line = format!(
            "{}\t{}\t{}\t{}\t{}\t",
            r.start,
            r.end,
            e.can_undo() as u8,
            e.can_redo() as u8,
            if e.command_state(Command::Align(TextAlign::Right)) == CheckState::On {
                "right"
            } else if e.command_state(Command::Align(TextAlign::Center)) == CheckState::On {
                "center"
            } else {
                "left"
            }
        );
        for s in e.spans() {
            let a = s.attributes;
            write!(
                line,
                "{}-{}:{}{}{},",
                s.bytes.start, s.bytes.end, a.bold as u8, a.italic as u8, a.underline as u8
            )
            .unwrap();
        }
        line.push('\t');
        for b in e.text().as_bytes() {
            write!(line, "{b:02x}").unwrap();
        }
        std::fs::write(path, line).unwrap();
    }
}
