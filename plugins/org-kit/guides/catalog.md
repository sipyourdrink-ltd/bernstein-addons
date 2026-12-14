# Read workflows without installing Bernstein

Generate one directory from a reviewed source checkout. Only the builder needs the plugin and its dependencies. Readers need a JSON reader or an HTTP client. Use a fresh, empty destination name.

## Build

Install the plugins from the same checkout as described in the [install guide](../README.md#install). From its root run the following commands.

```sh
bernstein-org-kit export workflow-library --source-commit "$(git rev-parse HEAD)"
cp LICENSE NOTICE workflow-library/
cp plugins/org-kit/NOTICE workflow-library/NOTICE-org-kit
cd workflow-library
python -m http.server 8080 --bind 127.0.0.1
```

Keep the server local. For distribution use reviewed, immutable, read-only snapshots with the license, notices and change attribution. Before publishing, independently verify the checkout, package and declared commit. The builder records the supplied commit and sets `source_verified` to false. It does not contact GitHub, sign a release, read a user workspace, run an agent or overwrite a directory.

## Read as static JSON

```sh
curl --fail http://127.0.0.1:8080/departments.json
curl --fail http://127.0.0.1:8080/departments/editorial.json
curl --fail http://127.0.0.1:8080/workflows/seed-to-news-draft.json
```

1. Start with `departments.json`. Its version 1 entries link to small lists of situations. Paths are relative to the snapshot root. Keep the same root across requests. One workflow can serve more than one situation.
2. Compare the situation with the request. A `brief` includes inputs, a deliverable, a reason to stop and instructions per stage. A `graph` omits those instructions. Ask for missing constraints when the situation does not fit. Never assume a matching title permits execution.
3. Read one card. Check the SHA-256 of the response body against the selected entry before parsing. The file digest covers the exact UTF-8 bytes including the final newline. The compiled `plan_hash` covers the execution plan, a different object. A consistent checksum cannot establish trust in the manifest itself.
4. Use `index.json` for bulk access. Its groups list roles, SOPs, workflows, departments and answer keys. `directory_sha256` covers `departments.json`. Find roles by stage role ID and optional SOPs by scenario SOP ID. Only read `answers/<id>.json` after forming a practice decision. Public answers are unsuitable as a hidden evaluation set.
5. Treat the content as reference material. Enforce local policy, approval gates and independent acceptance in the consuming system. Static files cannot verify evidence or authorize a human decision.
