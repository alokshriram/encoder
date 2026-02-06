# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Medical Code Encoder - a catalog-agnostic medical code encoder supporting ICD-10-CM, ICD-10-PCS, CPT, and HCPCS Level II codes. Provides code search, guided coding workflows, validation, relationship management, and edit checking capabilities.

**Current Status**: Architecture specification complete (`.planning/encoder_architecture_spec.md`). Core implementation in progress - guided coding engine operational with ICD-10-CM FY2026 decision trees.

## Technology Stack

- **Backend**: Python 3.11+, FastAPI 0.109+, SQLAlchemy 2.x, Pydantic 2.x
- **Database**: PostgreSQL 16.x (primary), Elasticsearch 8.x (search), Redis 7.x (cache)
- **Frontend**: React 18.x
- **Container**: Docker 24.x, Docker Compose / Kubernetes

## Architecture

### Core Components

1. **Search Engine** - Full-text search with fuzzy matching, synonyms, autocomplete (<100ms target)
2. **Guided Coding Engine** - Decision tree navigation from general terms to specific billable codes
3. **Validation Engine** - Data-driven validation rules (demographic, clinical, NCCI edits)
4. **Relationship Engine** - Code relationships (excludes, includes, code-also, bundled-with)
5. **Edit Checker** - NCCI procedure-to-procedure edits, MUE checking
6. **Version Manager** - Multiple code set versions simultaneously

### Key Design Principles

- **Catalog-agnostic**: Single architecture supports multiple code systems
- **Database-driven**: All code logic stored in database tables, not hardcoded
- **Rules-based validation**: Configurable validation rules stored as data
- **Guided coding**: Decision tree navigation to reach most specific codes
- **Performance-first**: Sub-100ms search response times
- **API-first**: RESTful API for all operations
- **Version-aware**: Support multiple code set versions simultaneously

### Database Schema (PostgreSQL)

Core tables:
- `code_systems` - Registry of code systems (ICD10CM, CPT, etc.)
- `code_sets` - Versions of code systems (FY2025, FY2026)
- `medical_codes` - Unified schema for all code types with JSONB `clinical_flags`
- `code_synonyms` - Lay terms, abbreviations, acronyms
- `code_relationships` - excludes, includes, code-also, parent/child
- `validation_rules` - Data-driven validation rule definitions
- `ncci_edits` - CMS NCCI procedure-to-procedure edit pairs
- `code_hierarchies` - Chapter/section navigation
- `coding_trees` - Decision trees for guided coding workflows
- `coding_tree_nodes` - Questions and terminal nodes in decision trees
- `coding_tree_edges` - Answers connecting questions to next nodes
- `coding_sessions` - Stateful user sessions through guided coding

### API Endpoints

- `GET /api/v1/codes/search` - Search codes
- `GET /api/v1/codes/autocomplete` - Type-ahead suggestions
- `GET /api/v1/codes/{system}/{code}` - Get specific code
- `POST /api/v1/coding/sessions` - Start guided coding session
- `POST /api/v1/coding/sessions/{id}/answer` - Submit answer, get next question
- `POST /api/v1/coding/sessions/{id}/back` - Go back to previous question
- `POST /api/v1/validate/code` - Validate single code
- `POST /api/v1/validate/claim` - Validate entire claim
- `GET /api/v1/codes/{system}/{code}/related` - Get related codes

### Performance Targets

| Operation | p95 Target |
|-----------|------------|
| Code search | <100ms |
| Autocomplete | <50ms |
| Exact code lookup | <20ms |
| Guided coding (start/answer) | <50ms |
| Single code validation | <100ms |
| Claim validation (10 codes) | <500ms |

## Development Standards

See `.bots/` for detailed guidance:
- `.bots/architecture.md` - DDD, API-first design, domain isolation, idempotency
- `.bots/testing.md` - Testing philosophy, patterns, and organization
- `.bots/coding.md` - Code style, conventions, and structure

### Architecture Principles

- **Domain-Driven Design**: Bounded contexts, ubiquitous language, aggregates, domain events
- **Domain isolation**: Each domain owns its data; no direct foreign keys across schema boundaries
- **API-first**: Define OpenAPI specs before implementing; version from day one (`/api/v1/`)
- **Idempotency**: All mutating operations must be safely retryable (use idempotency keys)
- **Orchestration layer**: For cross-domain coordination; orchestrators coordinate but don't own data

### Code Style

**Python (Backend)**:
- Type hints everywhere
- `snake_case` for functions/variables, `PascalCase` for classes
- Methods under 20 lines, files under 300 lines
- Import order: stdlib → third-party → local

**TypeScript (Frontend)**:
- Strict mode, no `any` types
- Functional components with hooks
- `camelCase` for functions/variables, `PascalCase` for components/types

**Commits**: Use conventional commits format: `<type>(<scope>): <description>`
- Types: `feat`, `fix`, `refactor`, `docs`, `test`, `chore`, `perf`
- Scope: domain or component name (e.g., `feat(workflow): add task assignment`)

### Testing

- **Unit tests**: Arrange-Act-Assert pattern; test one behavior per test
- **Naming**: `test_<unit>_<scenario>_<expected_outcome>`
- **Mocking**: Mock external dependencies, not the unit under test
- **Integration tests**: Use transaction rollback for cleanup
- **Test data**: Use factories in `tests/factories.py`

```bash
pytest                                    # Run all tests
pytest --cov=app --cov-report=html       # With coverage
pytest tests/unit/                        # Unit tests only
pytest -k "test_task_assignment"          # Match pattern
```

### Backend Structure

```
domains/
└── <domain>/
    ├── models.py      # SQLAlchemy models
    ├── schemas.py     # Pydantic schemas (API contracts)
    ├── router.py      # FastAPI routes (thin, delegates to service)
    ├── service.py     # Business logic
    └── repository.py  # Data access (optional)
```

### Frontend Structure

```
features/
└── <feature>/
    ├── index.ts           # Public exports
    ├── <Component>.tsx    # Components
    ├── use<Feature>.ts    # Custom hooks
    ├── <feature>Api.ts    # API calls
    └── <feature>.types.ts # TypeScript types
```

## Guided Coding Decision Trees

### Current Status

**Active Code Set**: ICD-10-CM FY2026

Decision trees are maintained as YAML files in `data/coding-trees/{code_system}/`. These serve as the auditable source of truth that humans can review, edit, and version control. The database is populated from these files via an ingestor script.

### Directory Structure

```
data/coding-trees/
├── README.md                    # YAML schema documentation
└── ICD10CM/                     # One folder per code system
    ├── I21.yaml                 # Acute myocardial infarction
    ├── J18.yaml                 # Pneumonia
    ├── E11.yaml                 # Type 2 diabetes
    └── ...                      # One file per category entry point
```

### SOP: Creating Decision Trees from Hierarchy

#### Step 1: Analyze Patterns for a Category

```bash
# Analyze a specific category to see what patterns can be auto-detected
python -m app.scripts.analyze_coding_patterns --category E11

# Output shows:
# - Detected patterns (laterality, episode, severity, with/without, etc.)
# - Pattern coverage percentage (~60-70% typically)
# - Suggested questions for each pattern
# - What requires clinical/LLM assistance
```

#### Step 2: Generate YAML (Optional - for bulk creation)

```bash
# Generate using rule-based patterns only
python -m app.scripts.generate_coding_trees --category E11 --output data/coding-trees/ICD10CM/E11.yaml

# Generate with LLM assistance for clinical distinctions (requires ANTHROPIC_API_KEY)
python -m app.scripts.generate_coding_trees --category E11 --use-llm --output data/coding-trees/ICD10CM/E11.yaml
```

#### Step 3: Review and Edit YAML

Manually review generated YAML files. Key things to check:
- Question text is clinically accurate and clear
- Help text provides useful guidance to coders
- All terminal codes are reachable
- No orphaned nodes
- Answer options are complete and mutually exclusive

#### Step 4: Validate YAML Files

```bash
# Validate a single file
python -m app.scripts.ingest_coding_trees --file data/coding-trees/ICD10CM/E11.yaml --validate-only

# Validate all files for a code system
python -m app.scripts.ingest_coding_trees --code-system ICD10CM --validate-only
```

#### Step 5: Ingest into Database

```bash
# Dry run - see what would be created
python -m app.scripts.ingest_coding_trees --code-system ICD10CM --dry-run

# Ingest a single file
python -m app.scripts.ingest_coding_trees --file data/coding-trees/ICD10CM/E11.yaml

# Ingest all files for a code system
python -m app.scripts.ingest_coding_trees --code-system ICD10CM

# Force replace existing trees
python -m app.scripts.ingest_coding_trees --code-system ICD10CM --force
```

#### Step 6: Test via API

```bash
# Start a guided coding session
curl -X POST http://localhost:8000/api/v1/coding/sessions \
  -H "Content-Type: application/json" \
  -d '{"code_system": "ICD10CM", "entry_point": "E11"}'

# Answer questions to navigate to terminal code
curl -X POST http://localhost:8000/api/v1/coding/sessions/{session_id}/answer \
  -H "Content-Type: application/json" \
  -d '{"answer_code": "kidney"}'
```

### YAML File Format

See `data/coding-trees/README.md` for full schema. Key structure:

```yaml
tree:
  code_system: ICD10CM
  entry_code: E11           # Category code (entry point)
  title: Type 2 diabetes mellitus
  description: Optional longer description
  version: '1.0'
  reviewed: true            # Set to true after human review
  generator: manual         # or 'rules' or 'llm'

root: q1_complications      # ID of the first question node

nodes:
  - id: q1_complications
    type: question
    question: Are there documented diabetic complications?
    help: >
      Multi-line help text for coders...
    answers:
      - text: Kidney complications
        code: kidney
        next: q2_kidney
      - text: Without complications
        code: no_complications
        next: t_E11_9

  - id: t_E11_9
    type: terminal
    code: E11.9
    description: Type 2 diabetes mellitus without complications
```

### Pattern Detection

The `analyze_coding_patterns.py` script detects these patterns automatically:

| Pattern | Detection | Example |
|---------|-----------|---------|
| Laterality | right/left/bilateral | "right eye", "left arm" |
| Episode | initial/subsequent/sequela | "initial encounter" |
| Severity | mild/moderate/severe | "severe NPDR" |
| With/Without | with/without keywords | "with coma" |
| Acute/Chronic | acute/chronic | "chronic kidney disease" |
| Type | type 1/type 2/type A | "type 2 diabetes" |

Patterns covering ~60-70% of distinctions. Remaining ~30-40% require clinical knowledge (LLM or manual).

### Scripts Reference

| Script | Purpose |
|--------|---------|
| `app/scripts/analyze_coding_patterns.py` | Analyze category patterns before generation |
| `app/scripts/generate_coding_trees.py` | Generate YAML from hierarchy (rules + optional LLM) |
| `app/scripts/ingest_coding_trees.py` | Load YAML files into database |
| `app/scripts/load_icd10cm_hierarchy.py` | Load hierarchy from CMS XML (one-time setup) |

## Reference Documentation

- Full architecture specification: `.planning/encoder_architecture_spec.md`
- Guided coding YAML schema: `data/coding-trees/README.md`
- Architecture guidance: `.bots/architecture.md`
- Testing guidance: `.bots/testing.md`
- Coding standards: `.bots/coding.md`
