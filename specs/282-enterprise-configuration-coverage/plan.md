# Implementation plan

Collect explicit structural metadata with the Python standard library. Keep registry entries and their signatures separate from per-source observations. Derive rows for referenced providers, configured agents, tools, plugins, skill roots and protected profiles. Support operator-supplied usage and authorization assertions with fixed fields for sources the parser cannot see. Reuse one inventory for JSON, Markdown and preview.

## Constitution check

Keep the preview read-only and bounded. Never load a plugin or environment, contact the network, use a source credential, read skill contents, change a signature, grant access or silently follow a symlink. No device operations or new services.

## Tasks

The unit job on PR 525 exposed missing reachability defaults. Reproduce with the existing installer test and check projection for all source references, including authorization settings. No live credentials are needed.

Complete the [task ledger](tasks.md) in order. Record executed gates and remaining live dependencies in [verification](verification.md).
