# Release workflow

Run the Rust rehearsal from a full checkout on Ubuntu 24.04 or macOS with the release Rust toolchain, Python 3.12 or newer, Git, curl and tar. Use a fresh output directory. Install the pinned Naga translator even when packaging on Linux. The candidate includes the Metal shaders for macOS.

```sh
cargo install naga-cli --locked --version "$(python3 scripts/shaders.py --naga-version)"
```

**During 0.3 development**, use `python3 scripts/check-registry prepare-dev target/glassloom-dev` for the [package rehearsal](../docs/integration.md#check-the-development-packages-on-mac). The workspace identifies as `0.3.0`. Leave [stable-version](stable-version) at the last published release until the new archives pass public verification. Public installation and download checks read this file independently of the workspace version. The [0.3.0 candidate inputs](0.3.0/) pin the package graph, standalone slider and archive checksums. Regenerate the affected checksums after changing package inputs.

Pushes to `dev` run **Development packages**. They rehearse the working tree with `prepare-dev`, then verify the archive manifest digest in every consumer job. The rehearsal produces nine archives. Each desktop application resolves five of them, including one shared GPUI core and the matching platform backend. Each consumer runs the installed README examples, tests the public API and builds all 14 packaged starters. Windows checks both opaque and D3D11 glass modes. The Mac also checks whether Cargo resolves the right backend for Linux and Windows on ARM64 and x64. Run the native jobs to verify window behavior.

The [Web workflow](../.github/workflows/glass-profiles.yml) labels push builds `Glassloom-Web-dev-<hash>.zip` using the first 12 characters of the ZIP’s SHA-256. Reproduce one with `python3 scripts/package-web --preview target/web`. A manual run on the reviewed `dev` revision builds `Glassloom-Web-0.3.0.zip`. Only the separate draft workflow on `main` can attach it after verifying the checksum.

## Rehearse the npm package

The Web workflow builds `@cloakyard/glassloom` from the same modules as the ZIP. It attaches the tested tarball to the run for seven days. It has no publish step or npm credentials.

From a full checkout, use Python 3.11 or newer, [the pinned Node.js version](../site/.node-version) and the npm version in [site/package.json](../site/package.json). Choose a fresh directory under `target/`. The packer checks the version against the Rust crate, checks the module and shader hashes, then compares every archive entry with the staged files.

```sh
npm --prefix site ci --ignore-scripts
site/node_modules/.bin/playwright install chromium firefox webkit
node site/scripts/test-web-consumer.mjs
python3 scripts/package-web --npm target/npm-check
archive="$PWD/target/npm-check/cloakyard-glassloom-0.3.0.tgz"
node site/scripts/test-npm-consumer.mjs "$archive"
GLASSLOOM_NPM_TARBALL="$archive" node site/scripts/test-react-consumer.mjs
npm publish "$archive" --dry-run --ignore-scripts --access public --registry=https://registry.npmjs.org/
```

Review the name, version, file list and integrity. If you intentionally changed the runtime, review the browser results from `node site/scripts/test-web-consumer.mjs --write` and the fixture diff before repacking. The JavaScript check runs the packaged README examples. The React check generates a strict TypeScript app and installs the same tarball. A dry run cannot confirm organization access.

### Publish an approved Web release

Only after release approval, use a [publisher account for the scope](https://docs.npmjs.com/creating-and-publishing-scoped-public-packages/) with two-factor authentication. Sign in with `npm login` if needed. Check the identity and verify the version is still unused on the public registry. Stop on an existing version or a permissions or network error.

```sh
npm whoami --registry=https://registry.npmjs.org/
npm view @cloakyard/glassloom@0.3.0 version --registry=https://registry.npmjs.org/
```

For an approved, unpublished version, [publish the exact tested tarball](https://docs.npmjs.com/cli/v11/commands/npm-publish/) from the rehearsal. Compare the registry integrity with the SHA-512 value from the dry run.

```sh
npm publish "$archive" --ignore-scripts --access public --registry=https://registry.npmjs.org/
npm view @cloakyard/glassloom@0.3.0 dist.integrity --registry=https://registry.npmjs.org/
```

Repeat the [install and slider check](../docs/integration.md#install-glassloom-web-with-npm) in a clean app. Remove temporary packages and test output after verification.

## Check the candidate

1. Review the changelog, setup instructions and package versions. When bumping the version, place the standalone registry example in `release/<version>/slider.rs`. Keep previous release files unchanged. After package inputs change, run `prepare-dev` in a new directory and review the new lockfile and hashes before running `prepare`.
2. Run the rehearsal. It does not upload packages. To reproduce a published archive after editing its README, keep the original package README as `release/<version>/crate-README.md`. Only `prepare` uses this snapshot. `prepare-dev` always uses `crates/glassloom/README.md`.

```sh
python3 -m unittest discover -s scripts -p 'test_install.py'
python3 -m unittest discover -s scripts -p 'test_registry*.py'
python3 scripts/check-registry prepare target/glassloom-0.3.0
cmp release/0.3.0/Cargo.lock target/glassloom-0.3.0/workspace/Cargo.lock
cmp release/0.3.0/SHA256SUMS target/glassloom-0.3.0/archives/SHA256SUMS
(cd target/glassloom-0.3.0/archives && shasum -a 256 --check SHA256SUMS)
python3 scripts/registry_status.py --candidate target/glassloom-0.3.0 --version 0.3.0
```

3. Run [Release candidate](../.github/workflows/release-candidate.yml) on the reviewed revision with **Install the released version from crates.io** off. Confirm **Reviewed release candidate** matched the committed lockfile and hashes. Confirm the token permits updates to every package.
4. Run `npm --prefix site ci` and `npm --prefix site run test:release-links`. Set `SITE_URL` for a local Worker or preview.
5. Run [Glass profiles and browser optics](../.github/workflows/glass-profiles.yml) manually on the reviewed revision to build the versioned Web ZIP. Match it to the version’s `WEB-SHA256SUMS`. Run [Attach Web ZIP to draft](../.github/workflows/stage-web.yml) on `main` with its artifact ID and an existing draft release.

## Publish and verify

- For a pending update, `registry_status.py` checks every previous version of that crate against the reviewed release manifests. Investigate missing, unexpected, yanked or mismatched entries before continuing.
- After approval, use the command and directory printed by `registry_status.py`. If interrupted, repeat the check with the same trusted candidate to exclude completed uploads. Stop on a mismatch or yanked version.
- After all packages are published, verify the new version explicitly against its reviewed manifest. For the final 0.3 release, use `python3 scripts/registry_status.py --version 0.3.0 --require-published`. Once it passes, update `release/stable-version` to `0.3.0` in the release documentation change. Keep previous manifests intact.
- Run **Release candidate** on the revision with the updated pin and enable **Install the released version from crates.io**. Confirm the logs name the new version. Check the three desktop jobs and both Windows modes. Verify the versioned crate, slider and surface pages on docs.rs.
- Date the changelog, open a new Unreleased section, and update the README, setup guides and site together. Record the public results in the version’s verification file.
- Publish the draft against the reviewed commit. Confirm the tag and download the Web ZIP signed out. On the revision with the updated pin and with `SITE_URL` unset, run `npm --prefix site run test:release-links -- --published` to check production and the Web checksum.
