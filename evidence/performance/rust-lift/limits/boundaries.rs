// Concentrate on the branches near the velocity cap, the end of the
// braking window and the signed zero handed to a new target.
#![allow(dead_code)]
mod after;
mod before;

fn main() {
    let mut count = 0;
    for period in [0.090_f32, 0.125, 0.205] {
        for to in [0_f32, 1.] {
            for from in [
                0_f32,
                f32::from_bits(1),
                f32::MIN_POSITIVE,
                1e-24,
                1e-8,
                0.001,
                0.125,
                0.33333,
                0.5,
                0.6,
                0.875,
                0.999,
                1_f32.next_down(),
                1.,
            ] {
                for sign in [1_f32, -1.] {
                    let margin = if sign > 0. { 1. - from } else { from };
                    let limit = 3. * margin / period;
                    for speed in [
                        0_f32,
                        f32::from_bits(1),
                        1e-21,
                        0.1,
                        1.,
                        32.,
                        64.,
                        limit.next_down().max(0.),
                        limit,
                        limit.next_up(),
                        2. * limit,
                    ] {
                        let velocity = sign * speed;
                        let stop = (0.5 * period).min(3. * margin / speed);
                        for t in [
                            0_f32,
                            f32::from_bits(1),
                            1e-9,
                            0.001,
                            stop.next_down().max(0.),
                            stop,
                            stop.next_up(),
                            period * 0.25,
                            period.next_down(),
                            period,
                        ] {
                            let before = before::lift(from, to, velocity, t, period);
                            let after = after::lift(from, to, velocity, t, period);
                            assert_eq!(
                                (before.0.to_bits(), before.1.to_bits()),
                                (after.0.to_bits(), after.1.to_bits()),
                                "{from} {to} {velocity} {t} {period}"
                            );
                            count += 1;
                        }
                    }
                }
            }
        }
    }
    println!("{count} boundary cases matched");
}
