---
description: "草擬 CHANGELOG 並經核可後執行版本發布與驗證"
---

# Release WeaMind

## Purpose

Use this prompt when the user asks to update the CHANGELOG or release a version. Prefer the Makefile and existing scripts. Keep the release workflow consistent and do not skip steps.

## Rules

1. Use the Makefile commands first.
2. Follow the standard release flow in order.
3. Write the proposed entry to `CHANGELOG.md` as an uncommitted draft so the user can review the actual diff, then wait for explicit approval.
4. Before approval, only edit the CHANGELOG draft; do not change versions, commit, tag, push, or release.
5. Keep the CHANGELOG user-facing, concise, and focused on product value.
6. Exclude non-functional changes such as spelling rules, documentation cleanup, routine dependency bumps, CI changes, refactors, and formatting-only edits.
7. For major or minor releases, write a fuller entry. For patch releases, keep the entry short.

## Required Approval Gate

After preparing the commit data:

1. Draft the complete CHANGELOG entry, including version, date, sections, and bullets.
2. Write the draft to `CHANGELOG.md` and show the exact diff to the user.
3. Report which source commits were included and which meaningful candidates were excluded.
4. Stop and wait for explicit approval such as `核可` or `approved`.

Before approval, do not:

- commit or publish the CHANGELOG draft
- edit `pyproject.toml` or `uv.lock`
- run `make changelog-release`
- create commits or tags
- push changes or trigger a release

Silence, a version request, or an ambiguous response is not approval. If the user requests revisions, update the uncommitted draft, show the revised diff, and wait for approval again.

## Release Flow

1. Check the current status with `make changelog-status`.
   - Confirm the current version and branch.
   - Count commits since the last release.
   - Review the summary of changes.
2. Prepare the release input with `make changelog-prepare VERSION=x.y.z`.
   - Collect commit data.
   - Review the generated writing guidance.
   - Identify the product-facing changes since the latest tag.
3. Draft the CHANGELOG entry using the prepared commits.
   - Use Keep a Changelog format.
   - Write in Traditional Chinese.
   - Focus on user value and product impact.
   - Add only meaningful product changes.
   - Write only the draft to `CHANGELOG.md`; leave version files untouched.
4. Present the exact diff and source-commit summary to the user, then stop.
5. After explicit user approval, confirm the CHANGELOG diff still matches the approved wording. The release script runs `git push origin main --tags`. Compare local tags with `origin` before proceeding; stop if you cannot verify that every tag to be pushed is authorized.
6. Release the version with `make changelog-release VERSION=x.y.z`.
   - Require a clean `main` branch except for the approved `CHANGELOG.md` change.
   - Update the version in `pyproject.toml`.
   - Run `uv lock` to refresh `uv.lock`.
   - Commit `CHANGELOG.md` separately.
   - Commit `pyproject.toml` and `uv.lock` as the version release.
   - Create and push the annotated version tag.
7. Verify the automated release results.
   - Confirm the main CI and CodeQL runs succeed.
   - Confirm GitHub Release creation succeeds.
   - Confirm the versioned multi-platform GHCR image is published.
   - Confirm the automated `weamind-infra` version-update PR was created or updated. If the script skipped the PR because there was no diff, verify that `manifests/deployment.yaml` on the infra repo's `main` already uses the target image. Otherwise report verification as incomplete.

## CHANGELOG Writing Rules

### Format

Use this heading format:

## [version] - YYYY-MM-DD

### Section Order

Include only sections that contain meaningful entries, in this order:

1. 新增
2. 修正
3. 改進

### Writing Style

- Use language that a general user can understand.
- Explain the user benefit, not just the implementation.
- Keep each bullet to one line when possible.
- Use bold text for the most important items.
- For major or minor releases, include richer detail.
- For patch releases, keep only one or two key items.

### Commit Filtering

Include commits that are clearly user-facing, such as:

- new features
- bug fixes
- user experience improvements
- security updates

Exclude commits that are not user-facing, such as:

- cSpell dictionary updates
- documentation micro-edits
- routine dependency version bumps without a user-facing or security impact
- CI changes
- refactors
- formatting-only changes

## Reference Commands

### Script Commands

- `./scripts/changelog.sh status`
- `./scripts/changelog.sh prepare [ver]`
- `./scripts/changelog.sh release <ver>`
- `./scripts/changelog.sh help`

### Git Reference Commands

- `git log --oneline <latest-tag>..HEAD`
- `git log --oneline --merges <latest-tag>..HEAD`
- `git diff --stat <latest-tag>..HEAD`

## Checklist

- Run `make changelog-status`.
- Run `make changelog-prepare VERSION=x.y.z`.
- Draft the CHANGELOG entry from the prepared commits.
- Write the uncommitted draft to `CHANGELOG.md` and show its diff and source commits.
- Receive explicit user approval of the current diff.
- Run `make changelog-release VERSION=x.y.z`.
- Confirm CI, CodeQL, GitHub Release, and GHCR publishing succeeded and verify the infra outcome in step 7.

## Output Requirements

When finishing, report:

1. the version being released
2. the source commits used
3. the files updated
4. the release commits and tag
5. the GitHub Release link and the infra PR link or evidence for the verified no-diff skip
6. the verification result
