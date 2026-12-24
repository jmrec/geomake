---
icon: lucide/bot
description: "Install the Geomake agent skill, read these docs as llms.txt or through Context7, and drive builds with the JSON Schema and machine-readable CLI output."
---

Geomake is meant to be driven by coding agents as well as people. It ships an Agent Skill, an LLM-friendly copy of these docs, a JSON Schema for `manifest.yml`, and JSON output from every inspecting command.

## Installing the skill

The skill covers the manifest rules, the CLI, the Python API, and recipes. It ships inside the Python package and at the repository root:

```bash
uvx library-skills            # installs skills bundled in installed packages, geomake included
npx skills add jmrec/geomake  # installs the copy kept in the repository
```

## Reading the documentation

These docs are published as plain text for LLMs at <https://docs.jmrecondo.com/geomake/llms.txt>. Fetch that instead of scraping the HTML pages. Context7 indexes the same content, guided by `context7.json` and the `docs/` folder in the repository.

## JSON Schema

The manifest schema is published at <https://docs.jmrecondo.com/geomake/schema.json>. Put it on line 1 of your manifest so editors and agents share one contract:

```yaml
# yaml-language-server: $schema=https://docs.jmrecondo.com/geomake/schema.json
```

`geomake schema` prints the always-current schema, and `geomake validate` checks a manifest against the rules before anything runs.

## Machine-readable CLI workflow

Inspect first, then build:

```bash
geomake list --json                                    # declared datasets, no building
geomake validate --check-sources --check-tools --json  # ok: true means safe to build
geomake build <dataset> --log-format json              # stdout: <path>  <sha256> per artifact
```

`geomake list --json` returns one `datasets[]` entry per dataset: `name`, `sources`, `steps`, `tools`, `out`, `output_path`, and `attribution`. `geomake validate --json` returns `ok` plus an `errors[]` list where each item has a `kind` (`manifest`, `unknown_dataset`, `missing_source`, `missing_tool`) and a `message`, and exits 1 when anything fails. During a build, logs stream to stderr as one JSON object per line, so stdout stays parseable.
