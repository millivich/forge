# BRS Review Tool — POC

A local-first tool that helps Business Analysts and Product Owners produce a high-quality Business Requirements Specification (BRS) and DevOps ticket pack through a multi-stage AI review pipeline.

## Features

- **Guided drafting** — enter a rough requirement narrative and let the AI structure it
- **Multi-agent review pipeline** — 5 specialist agents review the spec in sequence
- **Clarifying questions** — agents surface at most 3 questions per run to resolve ambiguities
- **Patch system** — agents propose changes; you preview before/after and accept or reject each
- **Quality gates** — per-section and global readiness gates prevent premature export
- **Export** — Markdown, DOCX, and Azure DevOps-compatible ticket pack (JSON + CSV)
- **Local persistence** — SQLite database; your data never leaves your machine (except LLM calls)

## Requirements

- Python 3.11+
- An Anthropic API key

## Install

```bash
git clone <repo>
cd forge
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Configure

```bash
cp .env.example .env
```

Edit `.env` and set your Anthropic API key:

```
ANTHROPIC_API_KEY=sk-ant-...
```

Optionally edit `config.toml` to change review limits, gate thresholds, or export paths.

## Run

```bash
streamlit run app.py
```

The app opens at `http://localhost:8501` in your browser.

## Workflow

1. **Home** — Create a new BRS document
2. **Draft** — Paste your requirement narrative; the Requirements Structurer agent generates an initial structure
3. **Editor** — Review and edit each BRS section using simple forms; see gate status in the sidebar
4. **Review** — Run the full 5-agent pipeline; review issues, answer questions, accept/reject patch suggestions
5. **Traceability** — Check FR → AC → Ticket coverage
6. **Export** — Download when all gates pass

## Agent Pipeline

| # | Agent | Role |
|---|-------|------|
| 1 | Requirements Structurer | Transforms narrative into structured BRS sections |
| 2 | Ambiguity Hunter | Identifies vague terms and raises clarifying questions |
| 3 | Edge Case Engineer | Identifies error paths and boundary conditions |
| 4 | Acceptance Criteria Engineer | Writes Given/When/Then ACs for each FR |
| 5 | DevOps Ticket Decomposer | Decomposes FRs into implementable Azure DevOps tickets |

## Quality Gates

A document reaches **Ready** status when:

- Problem statement, scope, stakeholders, FRs, and ACs all pass their section gates
- No blocker issues remain open
- All open questions are answered or dismissed
- Every FR has at least one acceptance criterion

## Modifying Agents

Agent skill definitions live in `skills/`. Each file is a Markdown document that serves as the system prompt for that agent. You can edit these files to adjust the agent's instructions, constraints, or output requirements without touching any Python code.

## Adding a New Agent

1. Create `skills/<new_agent_key>.md` following the skill file template
2. Add the agent key to `AGENT_PIPELINE` in `brs/orchestrator.py`
3. If the agent should ask questions, add it to `QUESTION_AGENTS` in `brs/orchestrator.py`

## Readiness Gates — Thresholds

Adjust in `config.toml`:

```toml
[gates]
min_functional_requirements = 3   # minimum FR count
min_success_metrics = 1           # minimum success metrics in problem section
min_ac_per_fr = 1                 # minimum ACs per FR
```

## Running Tests

```bash
pytest tests/ -v
```

The tests use an in-memory SQLite database and mock LLM calls — no API key is needed.

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `ANTHROPIC_API_KEY` | — | **Required.** Your Anthropic API key |
| `LLM_MODEL` | `claude-sonnet-4-6` | Model to use for agents |
| `DATABASE_PATH` | `./data/brs.db` | SQLite database location |
| `EXPORTS_PATH` | `./data/exports` | Where exported files are saved |
| `SKILLS_PATH` | `./skills` | Directory containing agent skill files |
| `LOG_LEVEL` | `INFO` | Logging verbosity (DEBUG, INFO, WARNING, ERROR) |

## Project Structure

```
forge/
├── app.py                 # Streamlit entry point
├── config.toml            # Application configuration
├── brs/                   # Core library
│   ├── config.py          # Configuration loader
│   ├── database.py        # SQLite connection and schema
│   ├── models.py          # Pydantic data models
│   ├── store.py           # CRUD operations
│   ├── patch.py           # Patch system
│   ├── gates.py           # Quality gates
│   ├── traceability.py    # FR→AC→Ticket coverage
│   ├── agent_runner.py    # LLM integration
│   ├── orchestrator.py    # Pipeline controller
│   └── export.py          # Export engine
├── pages/                 # Streamlit pages
├── skills/                # Agent skill definition files
├── schemas/               # JSON schemas for validation
└── tests/                 # Test suite
```
