# Repository rulesets

GitHub keeps rulesets in the repository's settings, not in files; these are
exports to apply to a repository made from the template (repository admins
only):

```bash
gh api -X POST repos/OWNER/REPO/rulesets --input .github/rulesets/main.json
gh api -X POST repos/OWNER/REPO/rulesets --input .github/rulesets/release-tags.json
```

- **main.json** (the default branch): no deletion, no force push; changes come
  through pull requests (no approval required, so a single maintainer can
  merge; review threads must be resolved; merge or squash); the CI jobs of
  `.github/workflows/ci.yml` must pass. Admins may bypass the rules only
  through a pull request.
- **release-tags.json** (`v*` tags): they cannot be deleted, moved or
  force-updated (admins may).

If you rename a CI job, rename its check in `main.json` too.
