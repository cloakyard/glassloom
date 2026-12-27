//! Single-process wall clock for the production scalar spring and SwiftUI.
use glassloom_spring::GlassSpring;
use std::{
    ffi::c_void,
    hint::black_box,
    time::{Duration, Instant},
};

unsafe extern "C" {
    fn spring_inputs(data: *const f64, count: usize) -> *mut c_void;
    fn spring_release(handle: *mut c_void);
    fn spring_evaluate(handle: *mut c_void, output: *mut f64, separate: bool);
}

struct Input {
    spring: GlassSpring,
    start: f64,
    target: f64,
    initial: f64,
    elapsed: Duration,
}

type Pair = [f64; 2];

#[inline(never)]
fn glassloom(inputs: &[Input], output: &mut [Pair]) {
    for (row, out) in inputs.iter().zip(output) {
        let sample = row
            .spring
            .sample(row.start, row.target, row.initial, row.elapsed);
        *out = [sample.value, sample.velocity];
    }
}

fn main() {
    let mut args = std::env::args().skip(1);
    let data = std::fs::read_to_string(args.next().unwrap()).unwrap();
    let mut rows = Vec::<[f64; 6]>::new();
    let mut expected = Vec::<Pair>::new();
    for line in data.lines() {
        let [period, bounce, from, to, v, t, x, speed]: [f64; 8] = line
            .split_whitespace()
            .map(|s| s.parse().unwrap())
            .collect::<Vec<_>>()
            .try_into()
            .unwrap();
        rows.push([period, bounce, from, to, v, t]);
        expected.push([x, speed]);
    }
    assert_eq!(rows.len(), 2480);
    let inputs: Vec<_> = rows
        .iter()
        .map(|&[period, bounce, start, target, initial, elapsed]| Input {
            spring: GlassSpring::new(Duration::from_secs_f64(period), bounce).unwrap(),
            start,
            target,
            initial,
            elapsed: Duration::from_secs_f64(elapsed),
        })
        .collect();
    // Swift copies all six doubles per row. Each evaluation writes two doubles
    // per row in the same order. The retained handle lives until the final call.
    let handle = unsafe { spring_inputs(rows.as_ptr().cast(), rows.len()) };
    let mut output = vec![[0.; 2]; rows.len()];
    let evaluate = |method: u8, out: &mut [Pair]| {
        match method {
            b'g' => glassloom(black_box(&inputs), out),
            b'u' | b'q' => unsafe {
                spring_evaluate(black_box(handle), out.as_mut_ptr().cast(), method == b'q');
            },
            _ => unreachable!(),
        }
        // Expose the whole output after every traversal, including the middle
        // passes. Keep summation, validation, printing and allocation out of time.
        black_box(out);
    };

    let warmup: usize = args.next().unwrap().parse().unwrap();
    let passes: usize = args.next().unwrap().parse().unwrap();
    let mut reference = std::collections::HashMap::new();
    for method in [b'g', b'u', b'q'] {
        output.fill([f64::NAN; 2]);
        for _ in 0..warmup {
            evaluate(method, &mut output);
        }
        for ([x, v], [start, speed]) in output.iter().zip(&expected) {
            assert!((x - start).abs() < 1e-6 && (v - speed).abs() < 2e-5);
        }
        reference.insert(method, output.clone());
    }
    let mut timings = Vec::new();
    for order in args {
        for method in order.bytes() {
            output.fill([f64::NAN; 2]);
            let start = Instant::now();
            for _ in 0..passes {
                evaluate(method, &mut output);
            }
            let elapsed = start.elapsed().as_nanos();
            assert_eq!(output, reference[&method]);
            timings.push((method, elapsed));
        }
    }
    unsafe { spring_release(handle) };
    for (method, elapsed) in timings {
        println!("{} {elapsed}", method as char);
    }
    for i in 0..rows.len() {
        let [x, v] = reference[&b'g'][i];
        let [u, w] = reference[&b'u'][i];
        let [q, s] = reference[&b'q'][i];
        println!("{x} {v} {u} {w} {q} {s}");
    }
}
