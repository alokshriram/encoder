# Coding Decision Trees

This directory contains YAML files defining guided coding decision trees for medical code selection.

## Directory Structure

```
coding-trees/
├── README.md           # This file
├── ICD10CM/           # ICD-10-CM decision trees
│   ├── I21.yaml       # Acute myocardial infarction
│   ├── J18.yaml       # Pneumonia
│   └── ...
├── CPT/               # CPT decision trees (future)
└── HCPCS/             # HCPCS decision trees (future)
```

## YAML Schema

Each file defines one decision tree starting from an entry code:

```yaml
# Metadata
tree:
  code_system: ICD10CM              # Required: ICD10CM, CPT, HCPCS
  entry_code: I21                   # Required: Entry point code
  title: Acute Myocardial Infarction
  description: Guided coding for acute MI
  version: "1.0"                    # Schema version
  generated: "2026-02-05"           # Generation date
  reviewed: false                   # Human review status
  generator: "rule-based"           # "rule-based", "llm", or "manual"

# Root node reference
root: q1_type

# All nodes in the tree
nodes:
  # Question node
  - id: q1_type                     # Unique identifier
    type: question
    question: What type of MI?      # Question text shown to user
    help: Clinical guidance text    # Optional help/context
    answers:
      - text: STEMI                 # Display text
        code: stemi                 # Machine-readable code
        next: q2_location           # Next node id (or terminal id)
      - text: NSTEMI
        code: nstemi
        next: t_i214

  # Terminal node
  - id: t_i214
    type: terminal
    code: I21.4                     # Final ICD-10-CM code
    description: Non-ST elevation (NSTEMI) myocardial infarction
```

## Field Reference

### Tree Metadata

| Field | Required | Description |
|-------|----------|-------------|
| `code_system` | Yes | Code system identifier |
| `entry_code` | Yes | Entry point code (category) |
| `title` | Yes | Human-readable title |
| `description` | No | Extended description |
| `version` | No | Schema version (default: 1.0) |
| `generated` | No | ISO date when generated |
| `reviewed` | No | Boolean - has human reviewed |
| `generator` | No | How it was created |

### Question Nodes

| Field | Required | Description |
|-------|----------|-------------|
| `id` | Yes | Unique node identifier |
| `type` | Yes | Must be "question" |
| `question` | Yes | Question text |
| `help` | No | Help text for clinicians |
| `answers` | Yes | List of possible answers |
| `answers[].text` | Yes | Display text |
| `answers[].code` | Yes | Answer code (lowercase, no spaces) |
| `answers[].next` | Yes | Next node id |
| `answers[].conditions` | No | Conditional logic |

### Terminal Nodes

| Field | Required | Description |
|-------|----------|-------------|
| `id` | Yes | Unique node identifier |
| `type` | Yes | Must be "terminal" |
| `code` | Yes | Final billable code |
| `description` | Yes | Code description |

## Workflow

1. **Generate**: `python -m app.scripts.generate_coding_trees --category I21`
2. **Review**: Human reviews/edits the YAML file
3. **Mark reviewed**: Set `reviewed: true` in the file
4. **Ingest**: `python -m app.scripts.ingest_coding_trees`

## Naming Convention

Files are named by their entry code: `{entry_code}.yaml`
- `I21.yaml` for category I21
- `S72.yaml` for category S72

## Validation

Run `python -m app.scripts.validate_coding_trees` to check:
- YAML syntax
- Required fields present
- Node references valid
- No orphan nodes
- Terminal codes exist in database
