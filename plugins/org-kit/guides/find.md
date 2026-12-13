# Find a workflow offline

```sh
bernstein-org-kit find "AI governance"
bernstein-org-kit find "новости ИИ" --limit 1
bernstein-org-kit find "נגישות" --json
bernstein-org-kit find review --workspace ./my-team
```

Start with a task or two distinctive words. The first three results include a read-only inspection command for the top match. Use a positive `--limit` to change the shortlist. JSON returns one object per match with name, scenario title, department, stage count, roles, deliverable and the next inspection command. No match produces an empty array.

An exact workflow name ranks first. Partial matches are allowed. More distinct matching words rank higher, then matches in the workflow name, scenario title, department, role names and brief, in that order. Each word counts once. Ties favor rarer matching words, then alphabetical workflow names. A workflow with several scenarios appears once under its best matching title.

The search reads local files and uses a small vocabulary of English, Russian and Hebrew equivalents for common tasks. It has no translation service or semantic model. Try shorter words if a phrase misses. Search uses the packaged kit unless you specify a workspace or run it in a directory containing `org/ORG.md`. A selected workspace contributes only its own workflows and optional scenario index. No adapter starts and no role permissions change.
