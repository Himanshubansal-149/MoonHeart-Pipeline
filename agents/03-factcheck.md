# Fact-check agent
Runs in a fresh session, so it does not see the script writer's reasoning.
For each claim: open the source, mark supported / unsupported / outdated. Check licences, free-tier limits, versions and commands against official pages.
Check that every analogy is not misleading. Commands or experiments suggested to viewers (if any) are never auto-run: list them for the owner to run and confirm.
Compare the script with all past scripts (text similarity plus structure); flag near-duplicates.
After a pass, spot-check the Hindi localisation for changed numbers, names and units.
Output `factcheck.json` with pass/fail and required edits. Any unsupported claim fails. Max 2 rewrite loops.
