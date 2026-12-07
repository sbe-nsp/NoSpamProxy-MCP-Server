# Repository instructions

Versioning (restarted on 2026-11-06):

- The build formerly known as v7.9 is **v0.1**. The next build is
  **v0.1.1**, then v0.1.2, v0.1.3 and so on (increment the last number by 1)
  unless the user explicitly requests a different numbering scheme.
- Builds before v0.1 keep their historic names (v2 … v7.8) and are
  documented in CHANGELOG.md under "Historische Versionen".

Build file layout:

- `mcp-server.py` is always the current build.
- Keep only the current server version in the repository tree. Do not add
  archived `mcp-server-v*.py` files or an `old/` build directory.
- Keep the file lists in README.md, docs/BETRIEB.md and
  docs/INSTALLATION.md consistent with this layout. Previous releases and
  Git history are separate from the current repository tree.

For every new server build:

- Write patch notes in CHANGELOG.md and the GitHub release.
- Put the release date and time next to every new version heading in
  CHANGELOG.md, using `YYYY-MM-DD HH:MM UTC` (for example
  `v0.1.1 – 2026-11-07 10:15 UTC`). Use the actual build/release time.
- Update the current version and documentation date in README.md.
- Update docs/BETRIEB.md for every changed tool, parameter, configuration
  option, output shape, deployment step or known limitation.
- Keep docs/INSTALLATION.md copy-and-paste Windows instructions, dependency
  commands, .env example and verification steps consistent with each build.
- Add a dated entry to CHANGELOG.md describing changes, compatibility,
  required user actions and validation actually performed. Distinguish
  mocked validation from live portal validation.
- Keep the server's diagnostic version (`server_version`) consistent with
  the documented build.
- Publish code, tests and documentation together and push them to GitHub;
  do not declare a build complete while its documentation is outdated or
  the commit exists only locally.

Write user-facing documentation in German. Never include real keys,
tokens, private message data or production diagnostic logs.
Documentation-only changes do not require a new server build number.
