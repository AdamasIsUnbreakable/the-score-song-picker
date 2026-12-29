# Test integrity

This is the published static site. No standalone application tests or runner
were found to replay. Pages deployment and guard success do not establish
correct behavior. Guard the generated index.html as a whole, plus the LAME
encoder directory and Pages marker. Regenerate upstream and never hand-edit
the generated page.

Before release, compare base and candidate offline in Chrome and Firefox
using a synthetic input you control. Check that a local VPK is produced and
inspect network requests. An attempted upload of the input is a regression.
Keep the input and output private. Record browser versions and results.

## Reviewing changes

Run `python3 -B scripts/test_guard/test_integrity.py -v` locally.
The ordinary PR workflow runs these checks with read access. After bootstrap,
the default branch workflow reads PR metadata and writes **Test integrity / review**
on the head commit. It never runs PR code. Review this installation manually.

Inspect the run log and diff. Check that new cases run and catch a broken result.
For edits or removals, record the old and new expectations, requested change,
reason and evidence. Investigate skips, missing assertions, filtered runs,
fixture changes and incomplete results. Fix unjustified weakening.
Workflows, guard code, testing guidance and test support also need review.

Only the human repository owner may leave a single unedited PR comment of the form
`Accept test changes #<number> <base-sha> <head-sha>` using the PR number and
both full lowercase SHAs from the log. Never delegate consent. Delete the comment
to revoke it and verify reevaluation. Refresh after base changes and recheck the
current SHA pair, CI results and coverage before merging.

This is a heuristic, advisory status. It may miss new helpers or semantic changes,
flag opaque files and share a status across PRs with the same head. Investigate
API errors or missing checks manually. It cannot prevent direct pushes.
No branch rules are configured by this installation.
