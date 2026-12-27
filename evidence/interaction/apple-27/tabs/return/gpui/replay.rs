#[test]
fn recorded() {
    let start = Instant::now();
    let style = GlassTabLens::default();
    let at = |t: f64| start + Duration::from_secs_f64(t);
    let mut motion = Motion::default();
    for line in std::fs::read_to_string(std::env::var("CONTACTS").unwrap())
        .unwrap()
        .lines()
    {
        let mut parts = line.split('#').next().unwrap().split_whitespace();
        let tag = parts.next().unwrap();
        let values: Vec<f64> = parts.map(|x| x.parse().unwrap()).collect();
        let v = |i: usize| px(values[i] as f32);
        match tag {
            "start" => {
                motion = Motion {
                    current: values[0] as usize,
                    keys: vec!["a".into(), "b".into(), "c".into()],
                    boxes: [1, 5, 9]
                        .iter()
                        .map(|i| Bounds::new(point(v(*i), v(i + 1)), size(v(i + 2), v(i + 3))))
                        .collect(),
                    ..Motion::default()
                };
                motion.sample(start, style);
            }
            "down" => {
                let p = point(v(1), v(2));
                let i = motion.target(p).unwrap();
                motion.begin(i, p, true, at(values[0]));
            }
            "move" => motion.track(point(v(1), v(2)), at(values[0])),
            "up" => {
                let t = at(values[0]);
                let j = motion.finish(Some(point(v(1), v(2))), t).unwrap();
                motion.sync(motion.keys.clone(), j, t);
            }
            "check" => {
                let f = motion.sample(at(values[0]), style);
                let b = f.optical_bounds(style);
                println!(
                    "REPLAY {} {} {} {} {} {}",
                    values[1],
                    f32::from(b.center().x),
                    f32::from(b.size.width),
                    f32::from(b.size.height),
                    f32::from(b.left()),
                    f32::from(b.top())
                );
            }
            _ => unreachable!(),
        }
    }
}
