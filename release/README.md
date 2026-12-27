# Release workflow

Run from a full checkout on Ubuntu 24.04 with the release Rust toolchain, Python 3.11 or newer, Git, curl and tar. Use a fresh output directory.

**During 0.3 development**, use `python3 scripts/check-registry prepare-dev target/glassloom-dev` for the [package rehearsal](../docs/integration.md#check-the-development-packages-on-mac). The workspace identifies as `0.3.0-dev.1`. Leave [stable-version](stable-version) at `0.2.0` while that is the published release. Public installation and download checks read this file independently of the workspace version. The reviewed candidate commands below use 0.2.0 as an example and require a checkout with the matching release inputs.

Pushes to `dev` run **Development packages**. They rehearse the working tree with `prepare-dev`, then verify the archive manifest digest in every consumer job. The version may still match the last release. These artifacts are for testing only. Each desktop consumer builds the packaged slider and runs the Rust examples from its README. If either file changes, the consumer also checks the published 0.2 copy. Windows runs both feature configurations.

The [Web workflow](../.github/workflows/glass-profiles.yml) labels push builds `Glassloom-Web-dev-<hash>.zip` using the first 12 characters of the ZIP’s SHA-256. Reproduce one with `python3 scripts/package-web --preview target/web`. Draft releases accept only versioned ZIPs.

## Check the candidate

1. Review the changelog, upgrade instructions and package versions. When bumping the version, place the standalone registry example in `release/<version>/slider.rs`. Keep previous release files unchanged. After package inputs change, run `prepare-dev` in a new directory and review the new lockfile and hashes before running `prepare`.
2. Run the rehearsal. It does not upload packages. To reproduce a published archive after editing its README, keep the original package README as `release/<version>/crate-README.md`. Only `prepare` uses this snapshot. `prepare-dev` always uses `crates/glassloom/README.md`.

```sh
python3 -m unittest discover -s scripts -p 'test_install.py'
python3 -m unittest discover -s scripts -p 'test_registry*.py'
python3 scripts/check-registry prepare target/glassloom-0.2.0
cmp release/0.2.0/Cargo.lock target/glassloom-0.2.0/workspace/Cargo.lock
(cd target/glassloom-0.2.0/archives && sha256sum --check ../../../release/0.2.0/SHA256SUMS)
python3 scripts/registry_status.py --candidate target/glassloom-0.2.0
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
