fn main() {
    use gpui::path_study;
    use std::time::Instant;
    if std::env::args().nth(1).as_deref() == Some("validate") {
        path_study::validate();
        return;
    }
    for kind in ["fill", "stroke", "rim", "replay"] {
        let n = if kind == "replay" { 12000 } else { 720 };
        let mut epoch = Instant::now();
        path_study::run(kind, n, || epoch = Instant::now());
        let ns = epoch.elapsed().as_nanos() as f64 / n as f64;
        println!("{kind} {ns:.3}");
    }
}
