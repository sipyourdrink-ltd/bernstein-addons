# bernstein-org-kit 0.3.0

This release packages the expanded workflow catalog and its local discovery,
practice, validation and next-stage commands. Install it together with the
unchanged role-pack dependency. Run these examples outside an initialized
workspace so that `find` searches the packaged catalog.

```sh
pip install \
  "bernstein-role-pack @ git+https://github.com/sipyourdrink-ltd/bernstein-addons@role-pack-v0.1.0#subdirectory=plugins/role-pack" \
  "bernstein-org-kit @ git+https://github.com/sipyourdrink-ltd/bernstein-addons@org-kit-v0.3.0#subdirectory=plugins/org-kit"
bernstein-org-kit --version
bernstein-org-kit find "bank reconciliation" --limit 1
bernstein-org-kit rehearse bank-reconciliation
```

## Changes since 0.2.0

- The full preset contains 50 roles, 16 SOPs, 161 workflows, 173 scenarios,
  9 authoring templates and 6 starter tasks.
- `rehearse` reads 161 fictional practice cases directly from the installed
  package, one per workflow. Workspace initialization does not copy them.
- Local `find`, `rehearse`, `next`, `doctor`, `trial` and catalog export paths
  make those workflows discoverable and inspectable without a model call.
- Workflow parsing, approval requirements, predecessor declarations and
  organization presets have additional validation. Invalid input is rejected
  before starting a stage.
- When a workflow contains malformed JSON, `find` names the file and exits
  without returning partial results. `doctor` reports configuration problems
  with a failing exit status. Local trial fixtures remain separate from real
  project evidence.

The package still supports Python 3.12 or newer and Bernstein `>=3.24,<5`.
`bernstein-role-pack` is unchanged at 0.1.0. Existing workspaces are not
automatically overwritten by an installation or upgrade.

Practice results, subprocess exits and a syntactically valid predecessor digest
do not establish acceptance or permission to act. Verify artifact bytes and
independent acceptance against the corresponding role-pack receipts. The
catalog includes preparation and review workflows; it does not grant regulated
or professional authority.

## Upgrade and rollback

Use the same two pinned requirements to upgrade an existing environment. Keep
your workspace and receipts. To restore the earlier package, replace the org-kit
tag in the install command with `org-kit-v0.2.0`; its older catalog and commands
will be available again. Package installation does not migrate workspace data.
Do not regenerate or replace an existing workspace as part of a package rollback.

Distribution remains the per-package annotated Git tag. There is no new PyPI
distribution channel, and earlier tags remain immutable.
