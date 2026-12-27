#!/bin/bash
# Run from the repository root after scripts/prepare. Only the temporary
# archive receives the private test module and its isolated Cargo build.
set -euo pipefail
study="$PWD/evidence/interaction/apple-27/tabs/trajectory/gpui"
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
export CONTACTS="$study/contacts.txt"
export CARGO_TARGET_DIR="$scratch/target" CARGO_BUILD_BUILD_DIR="$scratch/target"
export CARGO_INCREMENTAL=0 CARGO_PROFILE_TEST_DEBUG=0 CARGO_PROFILE_DEV_DEBUG=0
ln -s "$PWD/.deps" "$scratch/.deps"
for rev in a5384af3 fe8249e6; do
  git archive "$rev" Cargo.toml Cargo.lock build.rs src crates/glassloom | tar -x -C "$scratch"
  cat "$study/replay.rs" >> "$scratch/crates/glassloom/src/navigation/lens.rs"
  cargo test --manifest-path "$scratch/Cargo.toml" --locked -p glassloom --lib \
    navigation::lens::recorded -- --nocapture >"$scratch/$rev.log"
  grep '^REPLAY ' "$scratch/$rev.log" >"$scratch/$rev.txt"
  diff -u "$study/$rev.txt" "$scratch/$rev.txt"
  echo "Verified $(wc -l <"$scratch/$rev.txt") release samples on $rev"
done
