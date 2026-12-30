# Glassloom development

## Design rule

Use only SwiftUI Liquid Glass, iOS 27 and iPadOS 27 as design references. This applies to every platform, the website, examples, offline demos and artwork. Do not import, copy or cite another design system, its components, styles, tokens or templates. Follow the [design review](site/design/contract.md). Record the OS and input used for comparisons and identify unverified states.

## Workflow

- Use `dev` for ongoing work. Save progress in focused commits and push to `origin/dev`.
- When a milestone in [the release roadmap](docs/roadmap.md#release-milestones) is verified, open a pull request from `dev` into `main`. Include the supporting evidence and remaining limitations. Keep `main` changes on the pull request path.
- Use `python3 scripts/progress.py` to report pending component–platform verifications and the share with evidence. Keep open release checks separate. Never convert the checklist into an overall completion estimate.

## Repository size

- Commit source, user-facing assets, and the smallest inputs required by active tests. Keep generated evidence, recordings, logs, build products and temporary packages out of Git.
- Use a dedicated subdirectory of `target/` for a run. Remove its disposable output after validation. Keep original user media and work in progress separate.
- Record the reproduction command, measured result, OS, input and remaining gaps in the pull request or a short verification note. [Restore past comparisons](docs/integration.md#recheck-the-archived-comparisons) only when needed.
