# P—04 / SEREIN — case study notes

**Status:** Active development. SEREIN is a local-first software engineering orchestrator by Paul Howard Chavez, BSIT Student & Aspiring Software Developer. The repository does not contain a released desktop application, installer, public download, audited live agent integration, or production-hardened system. Implemented foundations are validated locally; autonomous scheduling, crash recovery, live agent integration, local inference, remote access, and hardening remain under development or planned.

## Published case study

The authoritative document is `assets/docs/SEREIN_Project_Case_Study.pdf`. It is copied into `public/assets/docs/` by `build.mjs` and published at `/paul-howard-portfolio/assets/docs/SEREIN_Project_Case_Study.pdf`.

The prior proposal remains at `assets/docs/SEREIN_Full_Project_Proposal_Paul_Howard_Chavez.pdf`. The case study is the current public status document.

The PDF must be supplied as a real, nonempty, readable file. It is not generated or replaced by this repository. The project entry, destination page, and PDF itself preserve the author attribution.

## Stated system summary

- Local-first orchestration core, task graphs, state persistence, and validation engines operate offline and locally.
- Integration with hosted AI coding agents (Codex CLI or OpenCode CLI) requires an active internet connection.
- Fully autonomous offline reasoning via local Ollama and Qwen3 inference models is a planned milestone.
- Implemented foundations include SQLite WAL state, workspace boundary validation, dependency-aware task lifecycle, subprocess supervision via Windows Job Objects, simulated Codex and OpenCode CLI adapters, scoped authorization and emergency stop, rollback checkpoints, and SHA-256 artifact integrity verification.
- Security posture is deny-by-default, with scoped human approval and a prohibition on credential access.
- Windows Job Objects manage process-tree lifetimes, not OS-level filesystem sandboxing.

## Verification data

- 342 discovered tests, 341 passing, 1 skipped due to a Windows filesystem condition.
- 74 tests in the orchestration suite.
- Verified development build: Python 3.15.2 on Windows.
- Test counts are agent-reported development results and are not a live production audit.

## Destination boundaries

- `projects/serein.html` is a static case study overview with architecture layers, development status, security posture, roadmap, verification data, a PDF download, and a Back to Project Network control.
- The Work card and Project Network node use explicit `ACTIVE DEVELOPMENT / CASE STUDY` labels and disclose planned milestones.
- The architecture flow is a selectable schematic labelled with implementation status; it is not a functioning assistant interaction.
- No fake screenshot, completed software demonstration, installer, or public release is presented.