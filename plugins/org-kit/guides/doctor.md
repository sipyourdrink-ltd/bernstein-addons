# Check a local workspace

Run `bernstein-org-kit doctor ./team` before working in an old or hand-edited directory. Append `--json` for a machine-readable report. Exit status 0 means the checked files are internally consistent. Exit status 1 indicates missing files, invalid links, inconsistent policy or unreadable data.

The command checks for `org/ORG.md`, the marker used for automatic workspace detection and the governance section in `AGENTS.md`. It reads the local hierarchy, role assignments, reviewer coverage, workflows, procedures and scenarios. For workflows with briefs it checks the expected template fields and scenario coverage. It reads the actual directory without a fallback to the installed catalog.

If an update preserved old files, initialize a second, empty directory using the same preset, compare both directories, and merge intended changes under human review. Check again before use. A clean result does not establish that a workspace includes the latest release, that all JSON Schema rules hold or that a real artifact has been accepted.
