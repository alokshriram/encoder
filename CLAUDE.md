# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Medical Code Encoder - a catalog-agnostic medical code encoder supporting ICD-10-CM, ICD-10-PCS, CPT, and HCPCS Level II codes. Provides code search, guided coding workflows, validation, relationship management, and edit checking capabilities.

**Current Status**: Architecture specification complete (`.planning/encoder_architecture_spec.md`), implementation not yet started.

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

## Reference Documentation

- Full architecture specification: `.planning/encoder_architecture_spec.md`
- Architecture guidance: `.bots/architecture.md`
- Testing guidance: `.bots/testing.md`
- Coding standards: `.bots/coding.md`
