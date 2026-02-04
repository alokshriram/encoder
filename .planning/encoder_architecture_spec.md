# Medical Code Encoder: Technical Architecture Specification

**Version:** 1.0  
**Date:** February 4, 2026  
**Author:** Medcode Engineering Team  
**Status:** Draft for Review

---

## Executive Summary

This document specifies the architecture for a **catalog-agnostic medical code encoder** that can operate with any medical coding system (ICD-10-CM, ICD-10-PCS, CPT, HCPCS Level II) by loading standardized code catalogs into a unified data model. The encoder provides code search, validation, relationship management, and edit checking capabilities.

**Key Design Principles:**
- **Catalog-agnostic**: Single architecture supports multiple code systems
- **Database-driven**: All code logic stored in database tables, not hardcoded
- **Rules-based validation**: Configurable validation rules stored as data
- **Guided coding**: Decision tree navigation to reach most specific codes
- **Performance-first**: Sub-100ms search response times
- **API-first**: RESTful API for all operations
- **Version-aware**: Support multiple code set versions simultaneously

---

## Table of Contents

1. [System Overview](#1-system-overview)
2. [Core Data Model](#2-core-data-model)
3. [Component Architecture](#3-component-architecture)
4. [Code Search Engine](#4-code-search-engine)
5. [Guided Coding Engine](#5-guided-coding-engine)
6. [Validation Engine](#6-validation-engine)
7. [API Specifications](#7-api-specifications)
8. [Performance Requirements](#8-performance-requirements)
9. [Data Loading Pipeline](#9-data-loading-pipeline)
10. [Deployment Architecture](#10-deployment-architecture)
11. [Security & Compliance](#11-security--compliance)

---

## 1. System Overview

### 1.1 Purpose

The encoder provides medical coders with:
1. **Fast code search** with fuzzy matching and synonyms
2. **Guided coding** via decision tree navigation to most specific codes
3. **Code validation** against demographic and clinical rules
4. **Edit checking** (NCCI, MUE, age/sex edits)
5. **Code relationships** (excludes, includes, code-also)
6. **Real-time feedback** on code selection impact

### 1.2 High-Level Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                     CLIENT LAYER                             │
│  React SPA │ Mobile App │ EHR Integration │ CLI Tools        │
└──────────────────────────┬──────────────────────────────────┘
                           │ REST API (HTTPS)
┌──────────────────────────┴──────────────────────────────────┐
│                     API GATEWAY LAYER                        │
│  FastAPI │ Authentication │ Rate Limiting │ Request Logging  │
└──────────────────────────┬──────────────────────────────────┘
                           │
┌──────────────────────────┴──────────────────────────────────┐
│                  APPLICATION LAYER                           │
│                                                               │
│  ┌─────────────┐  ┌──────────────┐  ┌─────────────────┐    │
│  │   Search    │  │   Guided     │  │   Validation    │    │
│  │   Engine    │  │   Coding     │  │     Engine      │    │
│  └─────────────┘  └──────────────┘  └─────────────────┘    │
│                                                               │
│  ┌─────────────┐  ┌──────────────┐  ┌─────────────────┐    │
│  │Relationship │  │    Edit      │  │    Version      │    │
│  │   Engine    │  │   Checker    │  │    Manager      │    │
│  └─────────────┘  └──────────────┘  └─────────────────┘    │
│                                                               │
│  ┌───────────────────────────────────────────────────────┐  │
│  │                     Cache Layer                        │  │
│  └───────────────────────────────────────────────────────┘  │
└──────────────────────────┬──────────────────────────────────┘
                           │
┌──────────────────────────┴──────────────────────────────────┐
│                     DATA LAYER                               │
│                                                               │
│  ┌──────────────────────────────────────────────────────┐   │
│  │         PostgreSQL Database (Primary)                 │   │
│  │  - Code Catalogs  - Validation Rules  - Relationships│   │
│  └──────────────────────────────────────────────────────┘   │
│                                                               │
│  ┌──────────────────────────────────────────────────────┐   │
│  │         Elasticsearch (Search Index)                  │   │
│  │  - Full-text search  - Fuzzy matching  - Synonyms    │   │
│  └──────────────────────────────────────────────────────┘   │
│                                                               │
│  ┌──────────────────────────────────────────────────────┐   │
│  │         Redis (Cache & Session Store)                │   │
│  │  - Search result cache  - Validation cache           │   │
│  └──────────────────────────────────────────────────────┘   │
└───────────────────────────────────────────────────────────────┘
```

### 1.3 Technology Stack

| Layer | Technology | Version | Purpose |
|-------|-----------|---------|---------|
| **Frontend** | React | 18.x | User interface |
| **API** | FastAPI | 0.109+ | RESTful API server |
| **Database** | PostgreSQL | 16.x | Primary data store |
| **Search** | Elasticsearch | 8.x | Full-text search index |
| **Cache** | Redis | 7.x | Caching & sessions |
| **Language** | Python | 3.11+ | Backend logic |
| **ORM** | SQLAlchemy | 2.x | Database abstraction |
| **Validation** | Pydantic | 2.x | Data validation |
| **Container** | Docker | 24.x | Containerization |
| **Orchestration** | Docker Compose / K8s | - | Deployment |

---

## 2. Core Data Model

### 2.1 Database Schema Design Principles

The data model is designed to be **code-system agnostic** by using a flexible schema that can represent any medical coding system's structure.

**Key Concepts:**
- **Code Systems**: ICD-10-CM, ICD-10-PCS, CPT, HCPCS-II
- **Code Sets**: Specific versions (e.g., FY2025, FY2026)
- **Codes**: Individual billable/non-billable codes
- **Relationships**: How codes relate to each other
- **Validation Rules**: Constraints on code usage

### 2.2 Core Tables

#### 2.2.1 Code System Registry

```sql
-- Defines the different code systems supported
CREATE TABLE code_systems (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code VARCHAR(20) UNIQUE NOT NULL,  -- 'ICD10CM', 'ICD10PCS', 'CPT', 'HCPCS2'
    name VARCHAR(100) NOT NULL,         -- 'ICD-10-CM Diagnosis Codes'
    description TEXT,
    governing_body VARCHAR(100),        -- 'CMS', 'AMA', 'WHO'
    update_frequency VARCHAR(50),       -- 'Annual', 'Quarterly', 'Semi-Annual'
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

-- Example data:
-- ('ICD10CM', 'ICD-10-CM Diagnosis Codes', 'CMS', 'Semi-Annual')
-- ('CPT', 'Current Procedural Terminology', 'AMA', 'Annual')
```

#### 2.2.2 Code Sets (Versions)

```sql
-- Represents specific versions of code systems (e.g., FY2025 ICD-10-CM)
CREATE TABLE code_sets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code_system_id UUID REFERENCES code_systems(id),
    version VARCHAR(50) NOT NULL,       -- 'FY2025', 'FY2026', '2025'
    effective_date DATE NOT NULL,       -- 2024-10-01
    end_date DATE,                      -- 2025-09-30 (NULL if current)
    is_active BOOLEAN DEFAULT TRUE,
    release_notes TEXT,
    source_url TEXT,                    -- Link to CMS/AMA download
    created_at TIMESTAMP DEFAULT NOW(),
    UNIQUE(code_system_id, version)
);

CREATE INDEX idx_code_sets_active ON code_sets(code_system_id, is_active) 
    WHERE is_active = TRUE;
```

#### 2.2.3 Medical Codes (Core Table)

**CRITICAL DESIGN**: This is the **heart** of the encoder. All code systems map to this unified schema.

```sql
CREATE TABLE medical_codes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code_set_id UUID REFERENCES code_sets(id),
    code VARCHAR(20) NOT NULL,                 -- 'I21.09', '99285', '02703Z4'
    
    -- Descriptive Information
    short_description VARCHAR(255),            -- Brief description (60 chars)
    long_description TEXT,                     -- Full description
    
    -- Classification
    category_code VARCHAR(20),                 -- Parent code (e.g., 'I21' for 'I21.09')
    subcategory_code VARCHAR(20),              -- Intermediate level
    
    -- Billing & Usage Metadata
    is_billable BOOLEAN DEFAULT FALSE,         -- Can this code appear on claims?
    is_header_code BOOLEAN DEFAULT FALSE,      -- Is this a parent/category code?
    requires_additional_digits BOOLEAN DEFAULT FALSE,
    
    -- Clinical Significance Flags (varies by code system)
    clinical_flags JSONB,                      -- Flexible JSON storage
    -- Example ICD-10-CM: {"mcc": true, "cc": false, "poa_required": true, "hac": false}
    -- Example CPT: {"add_on": false, "modifier_51_exempt": true, "telemedicine": true}
    
    -- Demographic Constraints
    age_min INTEGER,                           -- Minimum age (NULL = no limit)
    age_max INTEGER,                           -- Maximum age
    sex_restriction VARCHAR(10),               -- 'M', 'F', NULL (any)
    
    -- Usage Constraints
    max_units_per_day INTEGER,                 -- MUE value (for procedures)
    
    -- Temporal Metadata
    added_date DATE,                           -- When code was added to system
    deleted_date DATE,                         -- When code was retired (NULL if active)
    modified_date DATE,                        -- Last modification
    
    -- Search Optimization
    search_vector tsvector,                    -- PostgreSQL full-text search
    
    -- Audit
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    
    UNIQUE(code_set_id, code)
);

-- Indexes for performance
CREATE INDEX idx_codes_code ON medical_codes(code);
CREATE INDEX idx_codes_code_set ON medical_codes(code_set_id);
CREATE INDEX idx_codes_billable ON medical_codes(is_billable) WHERE is_billable = TRUE;
CREATE INDEX idx_codes_active ON medical_codes(code_set_id, deleted_date) 
    WHERE deleted_date IS NULL;
CREATE INDEX idx_codes_category ON medical_codes(category_code);
CREATE INDEX idx_codes_search ON medical_codes USING GIN(search_vector);
```

**Design Rationale:**
- **`clinical_flags` JSONB**: Allows each code system to have different metadata without schema changes
- **`age_min/max`, `sex_restriction`**: Enables demographic validation
- **`search_vector`**: PostgreSQL's built-in full-text search for fast lookups
- **Soft deletes**: `deleted_date` allows historical code lookups

#### 2.2.4 Code Synonyms & Search Terms

```sql
-- Maps lay terms and synonyms to medical codes
CREATE TABLE code_synonyms (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    medical_code_id UUID REFERENCES medical_codes(id),
    synonym_text TEXT NOT NULL,
    synonym_type VARCHAR(50),           -- 'lay_term', 'abbreviation', 'misspelling', 'acronym'
    language VARCHAR(10) DEFAULT 'en',  -- Support multi-language eventually
    search_vector tsvector,
    created_at TIMESTAMP DEFAULT NOW()
);

-- Examples:
-- ('heart attack', 'lay_term') → I21.x codes
-- ('MI', 'abbreviation') → I21.x codes
-- ('STEMI', 'acronym') → I21.0x codes

CREATE INDEX idx_synonyms_code ON code_synonyms(medical_code_id);
CREATE INDEX idx_synonyms_search ON code_synonyms USING GIN(search_vector);
```

#### 2.2.5 Code Relationships

```sql
-- Defines how codes relate to each other (excludes, includes, code-also, etc.)
CREATE TABLE code_relationships (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_code_id UUID REFERENCES medical_codes(id),
    target_code_id UUID REFERENCES medical_codes(id),
    relationship_type VARCHAR(50) NOT NULL,
    -- Types: 'excludes1', 'excludes2', 'includes', 'code_also', 'use_additional', 
    --        'parent', 'child', 'see', 'see_also', 'component_of', 'bundled_with'
    
    note TEXT,                          -- Human-readable explanation
    strength VARCHAR(20),               -- 'required', 'suggested', 'informational'
    
    -- For directional relationships
    is_bidirectional BOOLEAN DEFAULT FALSE,
    
    created_at TIMESTAMP DEFAULT NOW(),
    
    UNIQUE(source_code_id, target_code_id, relationship_type)
);

CREATE INDEX idx_relationships_source ON code_relationships(source_code_id, relationship_type);
CREATE INDEX idx_relationships_target ON code_relationships(target_code_id, relationship_type);

-- Example queries this enables:
-- "Show me all codes excluded by I21.09"
-- "What codes should I also consider when coding 99285?"
```

#### 2.2.6 Validation Rules

**CRITICAL**: This table makes validation logic **data-driven** instead of hardcoded.

```sql
CREATE TABLE validation_rules (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    rule_code VARCHAR(50) UNIQUE NOT NULL,     -- 'AGE_SEX_EDIT', 'NCCI_PTP', 'MUE_CHECK'
    rule_name VARCHAR(100) NOT NULL,
    rule_description TEXT,
    
    -- What this rule applies to
    applies_to_code_systems VARCHAR(100)[],    -- ['ICD10CM', 'CPT']
    
    -- Rule severity
    severity VARCHAR(20) NOT NULL,             -- 'error', 'warning', 'info'
    
    -- Rule logic (stored as JSON for flexibility)
    rule_definition JSONB NOT NULL,
    -- Example: {"type": "age_check", "field": "age_min", "operator": "gte"}
    -- Example: {"type": "sql_query", "query": "SELECT ..."}
    -- Example: {"type": "python_function", "function": "check_ncci_edit"}
    
    -- Execution priority (lower = runs first)
    execution_order INTEGER DEFAULT 100,
    
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

-- Pre-loaded validation rules
INSERT INTO validation_rules (rule_code, rule_name, severity, rule_definition) VALUES
('AGE_SEX_EDIT', 'Age and Sex Validation', 'error', 
    '{"type": "demographic_check", "checks": ["age_range", "sex_match"]}'::jsonb),
('POA_REQUIRED', 'Present on Admission Required', 'warning',
    '{"type": "metadata_check", "field": "clinical_flags.poa_required"}'::jsonb),
('MUE_CHECK', 'Medically Unlikely Edit Check', 'error',
    '{"type": "unit_check", "field": "max_units_per_day"}'::jsonb);
```

#### 2.2.7 NCCI Edit Pairs (Procedure-to-Procedure Edits)

```sql
-- Stores CMS National Correct Coding Initiative edits
CREATE TABLE ncci_edits (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code_set_id UUID REFERENCES code_sets(id),  -- Which code set version
    
    column_one_code VARCHAR(20) NOT NULL,       -- Primary code (gets paid)
    column_two_code VARCHAR(20) NOT NULL,       -- Bundled code (denied)
    
    modifier_indicator CHAR(1) NOT NULL,        -- '0' = no override, '1' = modifier can override
    
    edit_rationale TEXT,                        -- Why these codes conflict
    
    effective_date DATE NOT NULL,
    deletion_date DATE,                         -- When edit was removed
    
    created_at TIMESTAMP DEFAULT NOW(),
    
    UNIQUE(code_set_id, column_one_code, column_two_code)
);

CREATE INDEX idx_ncci_col1 ON ncci_edits(column_one_code);
CREATE INDEX idx_ncci_col2 ON ncci_edits(column_two_code);
CREATE INDEX idx_ncci_active ON ncci_edits(code_set_id, deletion_date) 
    WHERE deletion_date IS NULL;

-- Example: Can't bill 99285 (ED visit) with 99291 (Critical care) same day
-- ('99285', '99291', '0', 'ED visit is component of critical care')
```

#### 2.2.8 Code Hierarchies (for ICD-10-CM chapter/section navigation)

```sql
-- Optional: For hierarchical browsing (ICD-10-CM chapters, CPT sections)
CREATE TABLE code_hierarchies (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code_set_id UUID REFERENCES code_sets(id),
    
    parent_id UUID REFERENCES code_hierarchies(id),  -- NULL for root
    
    level_type VARCHAR(50),             -- 'chapter', 'section', 'category', 'subcategory'
    code_range_start VARCHAR(20),       -- 'I00' for Circulatory chapter
    code_range_end VARCHAR(20),         -- 'I99'
    
    title TEXT NOT NULL,                -- 'Diseases of the Circulatory System'
    description TEXT,
    
    display_order INTEGER,              -- For UI ordering
    
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_hierarchy_parent ON code_hierarchies(parent_id);
CREATE INDEX idx_hierarchy_codeset ON code_hierarchies(code_set_id);
```

#### 2.2.9 Guided Coding Tables

**CRITICAL DESIGN**: These tables support the question-answer workflow that guides coders from a general term to the most specific billable code.

```sql
-- Decision trees for guided coding (one per code category/concept)
CREATE TABLE coding_trees (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code_set_id UUID REFERENCES code_sets(id),

    root_node_id UUID,                    -- Entry point (set after nodes created)
    entry_code VARCHAR(20),               -- Category code that triggers this tree (e.g., 'S72')
    entry_terms TEXT[],                   -- Search terms that trigger this tree
    title VARCHAR(255) NOT NULL,          -- "Femur Fracture Coding"
    description TEXT,                     -- Help text for coders

    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_trees_entry_code ON coding_trees(code_set_id, entry_code);
CREATE INDEX idx_trees_active ON coding_trees(code_set_id, is_active) WHERE is_active = TRUE;

-- Nodes in the decision tree (questions or terminals)
CREATE TABLE coding_tree_nodes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tree_id UUID REFERENCES coding_trees(id) ON DELETE CASCADE,

    node_type VARCHAR(20) NOT NULL,       -- 'question', 'terminal', 'info'

    -- For question nodes
    question_text TEXT,                   -- "Which part of the femur?"
    help_text TEXT,                       -- Additional guidance for coders
    input_type VARCHAR(20),               -- 'single_choice', 'multi_choice', 'yes_no'

    -- For terminal nodes
    resolved_code VARCHAR(20),            -- Final code (e.g., 'S72.001A')
    requires_additional BOOLEAN DEFAULT FALSE,  -- Need to code additional conditions?
    additional_code_prompt TEXT,          -- "Also code any associated wound infection"

    -- For info nodes (display information, auto-advance)
    info_text TEXT,

    -- Display ordering
    display_order INTEGER DEFAULT 0,

    created_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_nodes_tree ON coding_tree_nodes(tree_id);
CREATE INDEX idx_nodes_type ON coding_tree_nodes(tree_id, node_type);

-- Edges connecting nodes (answers that lead to next question or terminal)
CREATE TABLE coding_tree_edges (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    from_node_id UUID REFERENCES coding_tree_nodes(id) ON DELETE CASCADE,
    to_node_id UUID REFERENCES coding_tree_nodes(id) ON DELETE CASCADE,

    -- The answer that triggers this edge
    answer_value VARCHAR(100) NOT NULL,   -- 'left', 'right', 'yes', 'displaced'
    answer_display TEXT NOT NULL,         -- "Left side" (shown in UI)

    -- Optional: Only show this edge if previous answers match
    condition JSONB,                      -- {"laterality": "bilateral"} or null

    -- Display ordering within a question's options
    display_order INTEGER DEFAULT 0,

    created_at TIMESTAMP DEFAULT NOW(),

    UNIQUE(from_node_id, answer_value)
);

CREATE INDEX idx_edges_from ON coding_tree_edges(from_node_id);
CREATE INDEX idx_edges_to ON coding_tree_edges(to_node_id);

-- Track coding sessions (stateful navigation through trees)
CREATE TABLE coding_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tree_id UUID REFERENCES coding_trees(id),
    user_id UUID,                         -- Who is coding (optional, for analytics)

    current_node_id UUID REFERENCES coding_tree_nodes(id),
    answers JSONB DEFAULT '{}',           -- {"part": "neck", "side": "left", "type": "displaced"}
    path UUID[] DEFAULT '{}',             -- Node IDs traversed (for back navigation)

    status VARCHAR(20) DEFAULT 'in_progress',  -- 'in_progress', 'completed', 'abandoned'
    resolved_codes VARCHAR(20)[],         -- Final code(s) selected

    -- Context passed in at session start
    initial_context JSONB,                -- {"search_term": "femur fracture", "patient_age": 45}

    started_at TIMESTAMP DEFAULT NOW(),
    completed_at TIMESTAMP,

    -- Session expiration (for cleanup)
    expires_at TIMESTAMP DEFAULT NOW() + INTERVAL '24 hours'
);

CREATE INDEX idx_sessions_user ON coding_sessions(user_id, status);
CREATE INDEX idx_sessions_tree ON coding_sessions(tree_id);
CREATE INDEX idx_sessions_expires ON coding_sessions(expires_at) WHERE status = 'in_progress';
```

**Design Rationale:**
- **`coding_trees`**: Entry point for guided coding, triggered by category codes or search terms
- **`coding_tree_nodes`**: Questions, terminals, or info displays in the decision flow
- **`coding_tree_edges`**: Answers that connect questions; supports conditional display
- **`coding_sessions`**: Stateful tracking allows resuming interrupted coding, back navigation, and analytics
- **Conditional edges**: Some options only appear based on previous answers (e.g., "bilateral" options)

**Example Tree: Femur Fracture (S72)**

```
Tree: "Femur Fracture Coding" (entry_code: S72)
│
├─ Q1: "Which part of the femur?" [single_choice]
│   ├─ "Head" → Q2a (head-specific questions)
│   ├─ "Neck" → Q2b
│   ├─ "Shaft" → Q2c
│   └─ "Distal end" → Q2d
│
├─ Q2b: "Which side?" [single_choice]
│   ├─ "Left" → Q3
│   ├─ "Right" → Q3
│   └─ "Unspecified" → Q3
│
├─ Q3: "Type of fracture?" [single_choice]
│   ├─ "Displaced" → Q4
│   └─ "Nondisplaced" → Q4
│
├─ Q4: "Episode of care?" [single_choice]
│   ├─ "Initial encounter" → TERMINAL(S72.001A)
│   ├─ "Subsequent encounter, routine healing" → TERMINAL(S72.001D)
│   ├─ "Subsequent encounter, delayed healing" → TERMINAL(S72.001G)
│   └─ "Sequela" → TERMINAL(S72.001S)
│
└─ TERMINAL: code="S72.001A", requires_additional=true
    └─ "Also code external cause if applicable (W00-Y99)"
```

### 2.3 Elasticsearch Index Schema

```json
{
  "settings": {
    "analysis": {
      "analyzer": {
        "medical_analyzer": {
          "type": "custom",
          "tokenizer": "standard",
          "filter": ["lowercase", "medical_synonym", "edge_ngram"]
        }
      },
      "filter": {
        "edge_ngram": {
          "type": "edge_ngram",
          "min_gram": 2,
          "max_gram": 20
        }
      }
    }
  },
  "mappings": {
    "properties": {
      "code": {"type": "keyword"},
      "code_set_id": {"type": "keyword"},
      "short_description": {
        "type": "text",
        "analyzer": "medical_analyzer"
      },
      "long_description": {
        "type": "text",
        "analyzer": "medical_analyzer"
      },
      "synonyms": {
        "type": "text",
        "analyzer": "medical_analyzer"
      },
      "category_code": {"type": "keyword"},
      "is_billable": {"type": "boolean"},
      "clinical_flags": {"type": "object"},
      "suggest": {
        "type": "completion",
        "analyzer": "medical_analyzer"
      }
    }
  }
}
```

---

## 3. Component Architecture

### 3.1 Core Components

#### 3.1.1 Search Engine Component

**Responsibility**: Fast, fuzzy code search across all code systems

**Key Features**:
- Full-text search with synonym matching
- Fuzzy matching (Levenshtein distance)
- Autocomplete/type-ahead
- Filter by code system, version, billable status
- Relevance scoring with boosting

**Implementation**:
```python
class CodeSearchEngine:
    """
    Handles all code search operations across code systems.
    """
    
    def __init__(self, es_client, db_session):
        self.es = es_client
        self.db = db_session
    
    def search(
        self,
        query: str,
        code_system: str = None,
        version: str = None,
        filters: dict = None,
        limit: int = 20
    ) -> List[CodeSearchResult]:
        """
        Multi-field search with boosting.
        
        Boosting strategy:
        - Exact code match: 10x
        - Code prefix match: 5x
        - Short description: 2x
        - Long description: 1x
        - Synonyms: 1.5x
        """
        pass
    
    def autocomplete(
        self,
        partial_query: str,
        code_system: str,
        limit: int = 10
    ) -> List[str]:
        """
        Type-ahead suggestions for search box.
        """
        pass
    
    def find_by_code(
        self,
        code: str,
        code_system: str,
        version: str = None
    ) -> Optional[MedicalCode]:
        """
        Direct code lookup (exact match).
        """
        pass
```

**Search Query Example**:
```python
# User types "heart attack" in search box
results = search_engine.search(
    query="heart attack",
    code_system="ICD10CM",
    version="FY2025",
    filters={"is_billable": True},
    limit=20
)

# Returns:
# [
#   {code: "I21.09", description: "ST elevation MI...", score: 8.5},
#   {code: "I21.3", description: "ST elevation MI...", score: 7.2},
#   ...
# ]
```

#### 3.1.2 Validation Engine Component

**Responsibility**: Validate code selections against all applicable rules

**Key Features**:
- Rule-driven validation (no hardcoded logic)
- Batch validation (validate entire claim)
- Severity-based filtering (errors vs warnings)
- Extensible rule system

**Implementation**:
```python
class ValidationEngine:
    """
    Executes validation rules against code selections.
    """
    
    def __init__(self, db_session):
        self.db = db_session
        self.rules = self._load_active_rules()
    
    def validate_single_code(
        self,
        code: str,
        context: ValidationContext
    ) -> List[ValidationResult]:
        """
        Validate a single code against context.
        
        ValidationContext includes:
        - patient_age, patient_sex, discharge_status
        - other_codes (for NCCI checking)
        - code_units (for MUE checking)
        """
        pass
    
    def validate_claim(
        self,
        codes: List[CodeWithContext],
        patient_demographics: PatientData
    ) -> ClaimValidationResult:
        """
        Validate entire claim (all codes together).
        
        Checks:
        - Individual code validity
        - Code pair conflicts (NCCI)
        - Sequencing rules
        - Required code combinations
        """
        pass
    
    def _execute_rule(
        self,
        rule: ValidationRule,
        code: MedicalCode,
        context: ValidationContext
    ) -> Optional[ValidationResult]:
        """
        Execute a single validation rule.
        
        Rule types:
        - demographic_check (age/sex)
        - metadata_check (POA, MCC/CC)
        - relationship_check (excludes)
        - edit_check (NCCI, MUE)
        - custom_sql
        - custom_python
        """
        pass
```

**Validation Flow**:
```
User selects code → 
  → Execute all applicable rules in priority order →
    → Collect errors/warnings →
      → Return aggregated results
```

**Example Validation Rules Execution**:
```python
# User selects: C50.911 (Female breast malignancy) for male patient
results = validator.validate_single_code(
    code="C50.911",
    context=ValidationContext(
        patient_age=68,
        patient_sex="M",
        code_system="ICD10CM"
    )
)

# Returns:
# [
#   ValidationResult(
#     severity="error",
#     rule="AGE_SEX_EDIT",
#     message="Code C50.911 (Malignant neoplasm of female breast) is invalid for male patient"
#   )
# ]
```

#### 3.1.3 Relationship Engine Component

**Responsibility**: Traverse and query code relationships

**Key Features**:
- Find related codes (excludes, includes, code-also)
- Suggest additional codes based on selections
- Detect conflicting code combinations
- Navigate hierarchies

**Implementation**:
```python
class RelationshipEngine:
    """
    Manages code-to-code relationships.
    """
    
    def get_related_codes(
        self,
        code: str,
        relationship_types: List[str],
        code_system: str
    ) -> Dict[str, List[RelatedCode]]:
        """
        Get all codes related by specified relationship types.
        
        Returns grouped by relationship type:
        {
          'excludes1': [code1, code2],
          'code_also': [code3],
          'includes': [code4, code5]
        }
        """
        pass
    
    def suggest_additional_codes(
        self,
        selected_codes: List[str],
        code_system: str
    ) -> List[CodeSuggestion]:
        """
        Based on selected codes, suggest others to consider.
        
        Logic:
        - Look up 'code_also' relationships
        - Check co-occurrence patterns (if ML model available)
        - Apply clinical guidelines
        """
        pass
    
    def detect_conflicts(
        self,
        code_list: List[str],
        code_system: str
    ) -> List[ConflictDetection]:
        """
        Find conflicting code combinations.
        
        Checks:
        - Excludes1 relationships (mutually exclusive)
        - NCCI edits
        """
        pass
    
    def get_hierarchy_path(
        self,
        code: str,
        code_system: str
    ) -> List[HierarchyNode]:
        """
        Get full breadcrumb path for code.
        
        Example: I21.09 →
          [
            "Diseases of the Circulatory System (I00-I99)",
            "Ischemic Heart Diseases (I20-I25)",
            "Acute Myocardial Infarction (I21)",
            "ST elevation MI, other coronary artery (I21.09)"
          ]
        """
        pass
```

#### 3.1.4 Edit Checker Component

**Responsibility**: NCCI and MUE edit checking

**Key Features**:
- Check procedure-to-procedure edits
- Validate units against MUE limits
- Handle modifier override logic
- Batch checking for claim validation

**Implementation**:
```python
class EditChecker:
    """
    Handles NCCI PTP and MUE edits.
    """
    
    def check_ncci_edits(
        self,
        procedure_codes: List[str],
        code_set_version: str
    ) -> List[NCCIViolation]:
        """
        Check all code pairs for NCCI conflicts.
        
        Algorithm:
        1. Generate all pairwise combinations
        2. Query ncci_edits table
        3. Return violations with modifier info
        """
        pass
    
    def check_mue(
        self,
        code: str,
        units: int,
        code_system: str
    ) -> Optional[MUEViolation]:
        """
        Check if units exceed MUE limit.
        """
        pass
    
    def suggest_modifier(
        self,
        code_pair: Tuple[str, str]
    ) -> Optional[ModifierSuggestion]:
        """
        If NCCI edit has modifier_indicator='1', 
        suggest appropriate modifier to override.
        """
        pass
```

#### 3.1.5 Version Manager Component

**Responsibility**: Handle multiple code set versions

**Key Features**:
- Automatic version selection based on date
- Version comparison (show code changes)
- Historical code lookups
- Migration path tracking

**Implementation**:
```python
class VersionManager:
    """
    Manages code set versions and temporal queries.
    """
    
    def get_active_version(
        self,
        code_system: str,
        as_of_date: date = None
    ) -> CodeSet:
        """
        Get the active code set version for a given date.
        
        If as_of_date is None, returns current version.
        """
        pass
    
    def compare_versions(
        self,
        code_system: str,
        from_version: str,
        to_version: str
    ) -> VersionDiff:
        """
        Show changes between versions:
        - Added codes
        - Deleted codes
        - Modified descriptions
        - Changed clinical flags
        """
        pass
    
    def map_code_across_versions(
        self,
        code: str,
        from_version: str,
        to_version: str
    ) -> Optional[str]:
        """
        Find equivalent code in different version.
        
        Uses CMS crosswalk files or internal mapping logic.
        """
        pass
```

#### 3.1.6 Guided Coding Engine Component

**Responsibility**: Navigate decision trees to guide coders from general terms to specific billable codes

**Key Features**:
- Session-based stateful navigation through coding trees
- Support for back navigation (undo previous answers)
- Conditional question display based on previous answers
- Integration with search (trigger guided coding from search results)
- Session persistence for resuming interrupted coding

**Implementation**:
```python
class GuidedCodingEngine:
    """
    Manages decision tree navigation for code selection.

    Workflow:
    1. Coder searches for "femur fracture"
    2. Search returns category code S72 with has_guided_coding=True
    3. Coder starts guided coding session
    4. Engine presents questions one at a time
    5. Coder answers questions
    6. Engine traverses tree based on answers
    7. Terminal node reached → return specific billable code
    """

    def __init__(self, db_session, cache_client):
        self.db = db_session
        self.cache = cache_client

    def find_tree_for_code(
        self,
        code: str,
        code_system: str,
        version: str = None
    ) -> Optional[CodingTree]:
        """
        Find guided coding tree for a category code.

        Matches on:
        - Exact entry_code match (e.g., 'S72')
        - Parent category match (e.g., 'S72.0' matches tree for 'S72')
        """
        pass

    def find_tree_for_search_term(
        self,
        term: str,
        code_system: str
    ) -> Optional[CodingTree]:
        """
        Find guided coding tree by search term.

        Matches against coding_trees.entry_terms array.
        """
        pass

    def start_session(
        self,
        tree_id: UUID,
        user_id: Optional[UUID] = None,
        initial_context: Optional[dict] = None
    ) -> CodingSession:
        """
        Start a new guided coding session.

        Returns session with first question ready.

        Args:
            tree_id: The coding tree to navigate
            user_id: Optional user for analytics
            initial_context: Optional context (patient age, search term, etc.)
        """
        pass

    def get_current_state(
        self,
        session_id: UUID
    ) -> SessionState:
        """
        Get current session state including current question or terminal result.

        Returns:
            SessionState with either:
            - current_question: Question with options
            - terminal_result: Final code(s) if coding complete
        """
        pass

    def submit_answer(
        self,
        session_id: UUID,
        answer_value: str
    ) -> SessionState:
        """
        Submit answer for current question and advance to next node.

        Args:
            session_id: Active coding session
            answer_value: The answer value (matches edge.answer_value)

        Returns:
            Updated SessionState with next question or terminal result
        """
        pass

    def go_back(
        self,
        session_id: UUID
    ) -> SessionState:
        """
        Return to previous question.

        Pops the last node from path and removes its answer.
        """
        pass

    def abandon_session(
        self,
        session_id: UUID
    ):
        """
        Mark session as abandoned (for analytics).
        """
        pass
```

**Guided Coding Flow**:
```
1. User searches: "femur fracture"
   ↓
2. Search returns category code S72 with has_guided_coding=True
   ↓
3. User clicks "Code with guided assistant"
   ↓
4. API: POST /api/v1/coding/sessions {tree_id or code}
   ↓
5. Engine creates session, returns first question:
   "Which part of the femur?"
   Options: [Head, Neck, Shaft, Distal end]
   ↓
6. User selects "Neck"
   ↓
7. API: POST /api/v1/coding/sessions/{id}/answer {answer: "neck"}
   ↓
8. Engine advances, returns next question:
   "Which side?"
   Options: [Left, Right, Unspecified]
   ↓
9. ... continues until terminal node ...
   ↓
10. Terminal reached: Return final code S72.001A
    with prompt: "Also code external cause if applicable"
```

### 3.2 Component Interaction Flow

**Example: User Searches for Code**

```
1. User types "heart attack" in search box
   ↓
2. React Frontend debounces input (300ms), calls API
   ↓
3. FastAPI receives GET /api/v1/codes/search?q=heart+attack&system=ICD10CM
   ↓
4. API calls SearchEngine.search()
   ↓
5. SearchEngine checks Redis cache (cache key: "search:ICD10CM:heart+attack")
   ↓
6. If cache miss:
   a. Query Elasticsearch with multi-field search
   b. Boost exact matches, synonyms
   c. Retrieve top 20 results
   d. Hydrate full code details from PostgreSQL
   e. Store in Redis (TTL: 5 minutes)
   ↓
7. Return JSON results to frontend
   ↓
8. Frontend renders code list with descriptions
```

**Example: User Validates Claim**

```
1. User selects codes for claim, clicks "Validate"
   ↓
2. Frontend calls POST /api/v1/validate with full claim data
   ↓
3. ValidationEngine.validate_claim() orchestrates:
   a. Version Manager determines active code set version
   b. For each code:
      - Validate against demographics (age/sex)
      - Check POA requirements
      - Check MUE limits
   c. For all code pairs:
      - Check NCCI edits (EditChecker)
      - Check excludes relationships (RelationshipEngine)
   d. Aggregate all errors/warnings
   ↓
4. Return ValidationResult with categorized issues
   ↓
5. Frontend displays:
   - Errors (red, must fix)
   - Warnings (yellow, should review)
   - Info (blue, suggestions)
```

---

## 4. Code Search Engine

### 4.1 Search Architecture

**Three-tier search strategy:**

1. **Fast Path** (Elasticsearch): Full-text, fuzzy, autocomplete
2. **Precise Path** (PostgreSQL): Exact code lookups, relationship queries
3. **Cached Path** (Redis): Recently searched queries

### 4.2 Search Query Processing

```python
class SearchQueryProcessor:
    """
    Transforms user queries into optimized search operations.
    """
    
    def parse_query(self, query: str) -> ParsedQuery:
        """
        Analyze query to determine search strategy.
        
        Query types:
        - Exact code: "I21.09" → Direct lookup
        - Code prefix: "I21" → Prefix search + hierarchy
        - Natural language: "heart attack" → Full-text + synonyms
        - Mixed: "I21 chest pain" → Combined strategy
        """
        if self._is_exact_code(query):
            return ParsedQuery(type="exact", term=query)
        elif self._is_code_prefix(query):
            return ParsedQuery(type="prefix", term=query)
        else:
            return ParsedQuery(type="fulltext", term=query)
    
    def _is_exact_code(self, query: str) -> bool:
        # Matches patterns like "I21.09", "99285", "02703Z4"
        return bool(re.match(r'^[A-Z0-9]{3,10}(\.[A-Z0-9]{1,5})?$', query))
```

### 4.3 Relevance Scoring

**Scoring factors:**

```
Final Score = (
    exact_match_boost * 10.0 +
    code_prefix_match * 5.0 +
    short_desc_match * 2.0 +
    long_desc_match * 1.0 +
    synonym_match * 1.5 +
    usage_frequency * 0.5 +
    recency_factor * 0.3
)
```

### 4.4 Search Performance Targets

| Operation | Target | Current |
|-----------|--------|---------|
| Autocomplete | < 50ms | - |
| Full search | < 100ms | - |
| Exact code lookup | < 10ms | - |
| Complex filter search | < 200ms | - |

### 4.5 Search API Examples

```http
### Simple search
GET /api/v1/codes/search?q=pneumonia&system=ICD10CM&limit=20

### With filters
GET /api/v1/codes/search?q=pneumonia
    &system=ICD10CM
    &version=FY2025
    &billable_only=true
    &category=J12-J18

### Autocomplete
GET /api/v1/codes/autocomplete?q=pneu&system=ICD10CM&limit=10

### Exact code lookup
GET /api/v1/codes/ICD10CM/I21.09?version=FY2025
```

---

## 5. Guided Coding Engine

The Guided Coding Engine provides a question-answer workflow that helps coders navigate from general search terms to the most specific billable code. This is essential for complex code hierarchies where multiple levels of specificity exist (e.g., ICD-10-CM fracture codes with laterality, type, and episode of care).

### 5.1 Guided Coding Workflow

```
┌─────────────────────────────────────────────────────────────────────────┐
│                        GUIDED CODING WORKFLOW                            │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                          │
│  1. ENTRY POINT                                                          │
│     ┌─────────────────────┐                                              │
│     │ User searches for   │──→ Search returns category code             │
│     │ "femur fracture"    │    S72 with has_guided_coding=true          │
│     └─────────────────────┘                                              │
│                │                                                         │
│                ▼                                                         │
│  2. SESSION START                                                        │
│     ┌─────────────────────┐                                              │
│     │ User clicks         │──→ POST /api/v1/coding/sessions             │
│     │ "Start guided coding"│   Creates new session, returns Q1          │
│     └─────────────────────┘                                              │
│                │                                                         │
│                ▼                                                         │
│  3. QUESTION LOOP                                                        │
│     ┌─────────────────────┐                                              │
│     │ Display question    │   "Which part of the femur?"                │
│     │ with options        │   [Head] [Neck] [Shaft] [Distal]            │
│     └─────────────────────┘                                              │
│                │                                                         │
│                ▼                                                         │
│     ┌─────────────────────┐                                              │
│     │ User selects answer │──→ POST /sessions/{id}/answer               │
│     │ "Neck"              │    Engine advances to next node             │
│     └─────────────────────┘                                              │
│                │                                                         │
│           ┌────┴────┐                                                    │
│           ▼         ▼                                                    │
│     [More Qs?]  [Terminal?]                                              │
│         │           │                                                    │
│         │           ▼                                                    │
│         │     ┌─────────────────────┐                                    │
│         │     │ Return final code   │  S72.001A                         │
│         │     │ with suggestions    │  "Also code external cause"       │
│         │     └─────────────────────┘                                    │
│         │                                                                │
│         └──→ Loop back to Question                                       │
│                                                                          │
│  4. NAVIGATION                                                           │
│     - User can go back: POST /sessions/{id}/back                        │
│     - User can abandon: DELETE /sessions/{id}                           │
│     - Sessions expire after 24 hours                                    │
│                                                                          │
└─────────────────────────────────────────────────────────────────────────┘
```

### 5.2 Integration with Search

Search results indicate when guided coding is available:

```python
class CodeSearchResult:
    code: str
    description: str
    is_billable: bool
    has_guided_coding: bool      # NEW: indicates tree exists
    guided_coding_tree_id: UUID  # NEW: tree ID for starting session
```

**Search Response Example**:
```json
{
  "results": [
    {
      "code": "S72",
      "description": "Fracture of femur",
      "is_billable": false,
      "has_guided_coding": true,
      "guided_coding_tree_id": "550e8400-e29b-41d4-a716-446655440000"
    }
  ]
}
```

### 5.3 Session State Management

Sessions track the coder's progress through the decision tree:

```python
@dataclass
class SessionState:
    session_id: UUID
    completed: bool

    # If not completed, current question
    current_question: Optional[Question]

    # If completed, terminal result
    terminal_result: Optional[TerminalResult]

    # Progress indicator
    progress: ProgressInfo

    # All answers so far (for display/debugging)
    answers: Dict[str, str]

@dataclass
class Question:
    node_id: UUID
    question_text: str
    help_text: Optional[str]
    input_type: str  # 'single_choice', 'multi_choice', 'yes_no'
    options: List[QuestionOption]

@dataclass
class QuestionOption:
    value: str       # Internal value (e.g., 'left')
    display: str     # Display text (e.g., 'Left side')

@dataclass
class TerminalResult:
    code: str
    description: str
    requires_additional: bool
    additional_prompt: Optional[str]
    suggested_codes: List[str]

@dataclass
class ProgressInfo:
    current_step: int
    estimated_total: int
    percentage: int
```

### 5.4 Conditional Logic

Some questions only appear based on previous answers:

```python
# Edge with condition: only show "Bilateral" option if anatomical site supports it
{
    "from_node_id": "q_laterality",
    "to_node_id": "q_bilateral_type",
    "answer_value": "bilateral",
    "answer_display": "Bilateral (both sides)",
    "condition": {
        "anatomical_site": ["knee", "hip", "wrist"]  # Only these support bilateral
    }
}
```

The engine filters options based on conditions:

```python
def _get_available_options(self, node_id: UUID, answers: dict) -> List[Edge]:
    edges = self.db.query(CodingTreeEdge).filter(
        CodingTreeEdge.from_node_id == node_id
    ).all()

    return [
        edge for edge in edges
        if self._condition_matches(edge.condition, answers)
    ]

def _condition_matches(self, condition: dict, answers: dict) -> bool:
    if not condition:
        return True

    for key, allowed_values in condition.items():
        if answers.get(key) not in allowed_values:
            return False

    return True
```

### 5.5 Tree Data Population

Decision trees can be populated via:

1. **Auto-generation from ICD-10 structure**: Parse the tabular XML to build trees based on code hierarchy and required specificity (7th character, laterality)

2. **Manual curation**: For complex clinical scenarios where the hierarchy alone isn't sufficient

3. **Hybrid**: Auto-generate base trees, then manually refine question wording and add clinical guidance

**Example: Auto-generating from ICD-10-CM structure**:

```python
class TreeGenerator:
    """
    Generates coding trees from ICD-10-CM tabular structure.
    """

    def generate_tree_for_category(
        self,
        category_code: str,  # e.g., 'S72'
        code_set_id: UUID
    ) -> CodingTree:
        """
        Build decision tree for a code category.

        Algorithm:
        1. Get all codes under category
        2. Identify differentiating factors:
           - Subcategory (anatomical site)
           - Laterality (left/right/unspecified)
           - Type (displaced/nondisplaced)
           - Episode (initial/subsequent/sequela)
        3. Build tree with questions for each factor
        4. Terminal nodes = billable codes
        """
        pass
```

### 5.6 Performance Considerations

**Caching**:
- Cache tree structure (changes only on code set updates)
- Don't cache sessions (user-specific, short-lived)

**Session Cleanup**:
- Expired sessions cleaned up via scheduled job
- Sessions auto-expire after 24 hours of inactivity

**Performance Targets**:
| Operation | Target |
|-----------|--------|
| Start session | < 50ms |
| Submit answer | < 30ms |
| Go back | < 30ms |
| Get session state | < 20ms |

---

## 6. Validation Engine

### 6.1 Validation Rule Types

#### 5.1.1 Demographic Validation

```python
class DemographicValidator:
    """
    Validates codes against patient demographics.
    """
    
    def validate_age(self, code: MedicalCode, patient_age: int) -> Optional[ValidationError]:
        if code.age_min is not None and patient_age < code.age_min:
            return ValidationError(
                severity="error",
                code="AGE_TOO_LOW",
                message=f"Code {code.code} requires minimum age {code.age_min}"
            )
        
        if code.age_max is not None and patient_age > code.age_max:
            return ValidationError(
                severity="error",
                code="AGE_TOO_HIGH",
                message=f"Code {code.code} requires maximum age {code.age_max}"
            )
        
        return None
    
    def validate_sex(self, code: MedicalCode, patient_sex: str) -> Optional[ValidationError]:
        if code.sex_restriction and code.sex_restriction != patient_sex:
            return ValidationError(
                severity="error",
                code="SEX_MISMATCH",
                message=f"Code {code.code} is only valid for {code.sex_restriction} patients"
            )
        
        return None
```

#### 5.1.2 Clinical Metadata Validation

```python
class ClinicalMetadataValidator:
    """
    Validates clinical flags and requirements.
    """
    
    def validate_poa_requirement(
        self,
        code: MedicalCode,
        poa_indicator: Optional[str]
    ) -> Optional[ValidationError]:
        """
        ICD-10-CM specific: Check Present on Admission indicator.
        """
        if code.clinical_flags.get("poa_required") and poa_indicator is None:
            return ValidationError(
                severity="warning",
                code="POA_MISSING",
                message=f"Code {code.code} requires Present on Admission indicator"
            )
        
        return None
    
    def validate_laterality(
        self,
        code: MedicalCode,
        laterality: Optional[str]
    ) -> Optional[ValidationError]:
        """
        Check if code requires left/right/bilateral specification.
        """
        if code.clinical_flags.get("laterality_required") and not laterality:
            return ValidationError(
                severity="error",
                code="LATERALITY_MISSING",
                message=f"Code {code.code} requires laterality specification"
            )
        
        return None
```

#### 5.1.3 Code Relationship Validation

```python
class RelationshipValidator:
    """
    Validates code combinations against relationship rules.
    """
    
    def validate_excludes(
        self,
        primary_code: MedicalCode,
        other_codes: List[MedicalCode]
    ) -> List[ValidationError]:
        """
        Check Excludes1 and Excludes2 relationships.
        
        Excludes1: Never report together (mutually exclusive)
        Excludes2: Not reported together unless different episodes
        """
        errors = []
        
        excludes1_relationships = self._get_relationships(
            primary_code.id,
            "excludes1"
        )
        
        for relationship in excludes1_relationships:
            if relationship.target_code_id in [c.id for c in other_codes]:
                errors.append(ValidationError(
                    severity="error",
                    code="EXCLUDES1_VIOLATION",
                    message=f"Code {primary_code.code} cannot be reported with "
                            f"{relationship.target_code.code} (Excludes1)"
                ))
        
        return errors
```

#### 5.1.4 Edit Rule Validation (NCCI, MUE)

```python
class EditValidator:
    """
    Validates against NCCI and MUE edits.
    """
    
    def validate_ncci(
        self,
        procedure_codes: List[str],
        code_set_version: str
    ) -> List[ValidationError]:
        """
        Check all procedure code pairs for NCCI conflicts.
        """
        errors = []
        
        # Generate all pairs
        for i, code1 in enumerate(procedure_codes):
            for code2 in procedure_codes[i+1:]:
                # Check both directions (code1, code2) and (code2, code1)
                edit = self._query_ncci_edit(code1, code2, code_set_version)
                
                if edit:
                    modifier_msg = ""
                    if edit.modifier_indicator == '1':
                        modifier_msg = " (Can override with appropriate modifier)"
                    
                    errors.append(ValidationError(
                        severity="error",
                        code="NCCI_CONFLICT",
                        message=f"NCCI Edit: {edit.column_one_code} bundles "
                                f"{edit.column_two_code}{modifier_msg}"
                    ))
        
        return errors
    
    def validate_mue(
        self,
        code: str,
        units: int,
        code_system: str
    ) -> Optional[ValidationError]:
        """
        Check Medically Unlikely Edit limits.
        """
        mue_limit = self._get_mue_limit(code, code_system)
        
        if mue_limit and units > mue_limit:
            return ValidationError(
                severity="error",
                code="MUE_EXCEEDED",
                message=f"Code {code} units ({units}) exceeds MUE limit ({mue_limit})"
            )
        
        return None
```

### 6.2 Validation Pipeline

```python
class ValidationPipeline:
    """
    Orchestrates all validation checks in priority order.
    """
    
    def __init__(self):
        self.validators = [
            DemographicValidator(),
            ClinicalMetadataValidator(),
            RelationshipValidator(),
            EditValidator()
        ]
    
    def execute(
        self,
        claim: ClaimData,
        context: ValidationContext
    ) -> ValidationReport:
        """
        Run all validators and aggregate results.
        
        Execution order:
        1. Fast validations first (demographic, metadata)
        2. Slower validations (relationships, edits)
        3. Stop on critical errors (configurable)
        """
        report = ValidationReport()
        
        # Phase 1: Individual code validation
        for code_entry in claim.diagnosis_codes + claim.procedure_codes:
            for validator in self.validators:
                errors = validator.validate_single(code_entry, context)
                report.add_errors(errors)
        
        # Phase 2: Code combination validation
        report.add_errors(
            self.validate_code_combinations(claim.all_codes, context)
        )
        
        # Phase 3: Sequencing validation
        report.add_errors(
            self.validate_sequencing(claim.diagnosis_codes)
        )
        
        return report
```

### 6.3 Validation Response Format

```json
{
  "valid": false,
  "summary": {
    "total_errors": 2,
    "total_warnings": 1,
    "total_info": 3
  },
  "results": [
    {
      "severity": "error",
      "code": "SEX_MISMATCH",
      "affected_code": "C50.911",
      "message": "Code C50.911 (Female breast malignancy) is invalid for male patient",
      "suggestion": "Consider C50.921 (Male breast malignancy)"
    },
    {
      "severity": "error",
      "code": "NCCI_CONFLICT",
      "affected_codes": ["99285", "99291"],
      "message": "NCCI Edit: 99285 bundles 99291 (Can override with modifier 25)",
      "suggestion": "Add modifier 25 to 99285 if services are distinct"
    },
    {
      "severity": "warning",
      "code": "POA_MISSING",
      "affected_code": "I21.09",
      "message": "Code I21.09 requires Present on Admission indicator"
    },
    {
      "severity": "info",
      "code": "SUGGEST_ADDITIONAL_CODE",
      "affected_code": "I21.09",
      "message": "Consider also coding I25.10 (Coronary atherosclerosis) if documented",
      "suggested_codes": ["I25.10", "I48.91"]
    }
  ]
}
```

---

## 7. API Specifications

### 7.1 API Design Principles

- **RESTful**: Resource-based URLs, standard HTTP methods
- **Versioned**: `/api/v1/...` for future compatibility
- **JSON**: All requests/responses in JSON
- **Paginated**: Large result sets use cursor-based pagination
- **Rate-limited**: 1000 requests/hour per API key (configurable)
- **Documented**: OpenAPI 3.0 spec auto-generated from FastAPI

### 7.2 Core Endpoints

#### 7.2.1 Code Search Endpoints

```http
### Search for codes
GET /api/v1/codes/search
Query Parameters:
  - q: string (required) - Search query
  - system: string (required) - Code system ('ICD10CM', 'CPT', 'HCPCS2')
  - version: string (optional) - Code set version (default: current)
  - billable_only: boolean (optional) - Only return billable codes
  - category: string (optional) - Filter by category code
  - limit: integer (optional, default: 20, max: 100)
  - offset: integer (optional, default: 0)

Response: 200 OK
{
  "query": "pneumonia",
  "system": "ICD10CM",
  "total": 156,
  "limit": 20,
  "offset": 0,
  "results": [
    {
      "code": "J18.9",
      "short_description": "Pneumonia, unspecified organism",
      "long_description": "Pneumonia, unspecified organism",
      "category": "J18",
      "is_billable": true,
      "clinical_flags": {
        "mcc": false,
        "cc": true,
        "poa_required": true
      },
      "relevance_score": 9.2
    }
  ]
}

### Autocomplete
GET /api/v1/codes/autocomplete
Query Parameters:
  - q: string (required, min 2 chars)
  - system: string (required)
  - limit: integer (optional, default: 10)

Response: 200 OK
{
  "suggestions": [
    "pneumonia",
    "pneumonia, bacterial",
    "pneumonia, viral",
    "pneumococcal pneumonia"
  ]
}

### Get specific code
GET /api/v1/codes/{system}/{code}
Path Parameters:
  - system: string - Code system
  - code: string - Code identifier
Query Parameters:
  - version: string (optional)
  - include_relationships: boolean (optional, default: false)

Response: 200 OK
{
  "code": "I21.09",
  "system": "ICD10CM",
  "version": "FY2025",
  "short_description": "ST elevation MI, other coronary artery",
  "long_description": "ST elevation (STEMI) myocardial infarction involving other coronary artery of anterior wall",
  "category": "I21",
  "is_billable": true,
  "clinical_flags": {
    "mcc": true,
    "cc": false,
    "poa_required": true,
    "hac": false
  },
  "age_min": null,
  "age_max": null,
  "sex_restriction": null,
  "relationships": [
    {
      "type": "excludes1",
      "code": "I25.2",
      "description": "Old myocardial infarction"
    },
    {
      "type": "code_also",
      "code": "I25.10",
      "description": "Atherosclerotic heart disease"
    }
  ]
}

### Browse code hierarchy
GET /api/v1/codes/{system}/hierarchy
Query Parameters:
  - parent_code: string (optional) - Start from this parent
  - level: string (optional) - chapter, section, category

Response: 200 OK
{
  "system": "ICD10CM",
  "level": "chapter",
  "nodes": [
    {
      "code": "I00-I99",
      "title": "Diseases of the Circulatory System",
      "child_count": 15,
      "has_children": true
    }
  ]
}
```

#### 7.2.2 Validation Endpoints

```http
### Validate single code
POST /api/v1/validate/code
Request Body:
{
  "code": "C50.911",
  "code_system": "ICD10CM",
  "context": {
    "patient_age": 68,
    "patient_sex": "M",
    "other_codes": ["I21.09", "E11.9"]
  }
}

Response: 200 OK
{
  "valid": false,
  "errors": [
    {
      "severity": "error",
      "code": "SEX_MISMATCH",
      "message": "Code C50.911 is only valid for female patients"
    }
  ]
}

### Validate entire claim
POST /api/v1/validate/claim
Request Body:
{
  "patient": {
    "age": 68,
    "sex": "M",
    "discharge_status": "01"
  },
  "diagnosis_codes": [
    {
      "code": "I21.09",
      "poa_indicator": "Y",
      "is_principal": true
    },
    {
      "code": "I50.9",
      "poa_indicator": "N",
      "is_principal": false
    }
  ],
  "procedure_codes": [
    {
      "code": "02703Z4",
      "units": 1
    }
  ],
  "code_system": "ICD10CM",
  "version": "FY2025"
}

Response: 200 OK
{
  "valid": true,
  "summary": {
    "total_errors": 0,
    "total_warnings": 1,
    "total_info": 2
  },
  "results": [...],
  "drg_impact": {
    "assigned_drg": "246",
    "description": "Percutaneous Cardiovascular Procedures with Drug-Eluting Stent with MCC",
    "weight": 2.5834,
    "estimated_payment": 12900
  }
}
```

#### 7.2.3 Relationship Endpoints

```http
### Get related codes
GET /api/v1/codes/{system}/{code}/related
Query Parameters:
  - types: string[] - Relationship types to include
    (excludes1, excludes2, includes, code_also, see, see_also)

Response: 200 OK
{
  "code": "I21.09",
  "relationships": {
    "excludes1": [
      {"code": "I25.2", "description": "Old myocardial infarction"}
    ],
    "code_also": [
      {"code": "I25.10", "description": "Atherosclerotic heart disease"}
    ]
  }
}

### Suggest additional codes
POST /api/v1/codes/suggest
Request Body:
{
  "selected_codes": ["I21.09", "02703Z4"],
  "code_system": "ICD10CM",
  "context": {
    "patient_age": 68,
    "setting": "inpatient"
  }
}

Response: 200 OK
{
  "suggestions": [
    {
      "code": "I25.10",
      "description": "Atherosclerotic heart disease",
      "reason": "Commonly co-occurs with I21.09",
      "confidence": 0.85
    },
    {
      "code": "I50.9",
      "description": "Heart failure, unspecified",
      "reason": "Frequent complication of STEMI",
      "confidence": 0.72
    }
  ]
}
```

#### 7.2.4 Version Management Endpoints

```http
### List available versions
GET /api/v1/versions/{system}

Response: 200 OK
{
  "code_system": "ICD10CM",
  "versions": [
    {
      "version": "FY2026",
      "effective_date": "2025-10-01",
      "end_date": null,
      "is_active": true,
      "is_current": true
    },
    {
      "version": "FY2025",
      "effective_date": "2024-10-01",
      "end_date": "2025-09-30",
      "is_active": false,
      "is_current": false
    }
  ]
}

### Compare versions
GET /api/v1/versions/{system}/compare
Query Parameters:
  - from: string - Source version
  - to: string - Target version

Response: 200 OK
{
  "from_version": "FY2025",
  "to_version": "FY2026",
  "summary": {
    "added_codes": 252,
    "deleted_codes": 36,
    "modified_codes": 13
  },
  "changes": {
    "added": [
      {"code": "Z68.55", "description": "Body mass index pediatile..."}
    ],
    "deleted": [
      {"code": "A77.40", "description": "Ehrlichiosis, unspecified"}
    ],
    "modified": [
      {
        "code": "A77.41",
        "old_description": "Ehrlichiosis chafensis",
        "new_description": "Ehrlichiosis chafeensis"
      }
    ]
  }
}
```

#### 7.2.5 Guided Coding Endpoints

```http
### Start guided coding session
POST /api/v1/coding/sessions
Request Body:
{
  "code_system": "ICD10CM",
  "entry_point": "S72",           # Category code OR
  "search_term": "femur fracture", # Search term (optional alternative)
  "context": {                     # Optional patient context
    "patient_age": 45,
    "patient_sex": "F"
  }
}

Response: 201 Created
{
  "session_id": "550e8400-e29b-41d4-a716-446655440000",
  "tree_id": "660e8400-e29b-41d4-a716-446655440001",
  "tree_title": "Femur Fracture Coding",
  "current_question": {
    "node_id": "770e8400-e29b-41d4-a716-446655440002",
    "question_text": "Which part of the femur?",
    "help_text": "Select the anatomical location of the fracture",
    "input_type": "single_choice",
    "options": [
      {"value": "head", "display": "Head of femur"},
      {"value": "neck", "display": "Neck of femur"},
      {"value": "shaft", "display": "Shaft of femur"},
      {"value": "distal", "display": "Distal end of femur"}
    ]
  },
  "progress": {
    "current_step": 1,
    "estimated_total": 5,
    "percentage": 20
  }
}

### Submit answer to current question
POST /api/v1/coding/sessions/{session_id}/answer
Request Body:
{
  "answer": "neck"
}

Response: 200 OK
{
  "session_id": "550e8400-e29b-41d4-a716-446655440000",
  "current_question": {
    "node_id": "880e8400-e29b-41d4-a716-446655440003",
    "question_text": "Which side?",
    "input_type": "single_choice",
    "options": [
      {"value": "left", "display": "Left"},
      {"value": "right", "display": "Right"},
      {"value": "unspecified", "display": "Unspecified"}
    ]
  },
  "answers_so_far": {
    "part": "neck"
  },
  "progress": {
    "current_step": 2,
    "estimated_total": 5,
    "percentage": 40
  }
}

### Submit answer - Terminal reached
POST /api/v1/coding/sessions/{session_id}/answer
Request Body:
{
  "answer": "initial"
}

Response: 200 OK
{
  "session_id": "550e8400-e29b-41d4-a716-446655440000",
  "completed": true,
  "terminal_result": {
    "code": "S72.001A",
    "description": "Fracture of unspecified part of neck of right femur, initial encounter",
    "is_billable": true,
    "requires_additional": true,
    "additional_prompt": "Also code external cause of injury (W00-Y99) if applicable"
  },
  "answers": {
    "part": "neck",
    "side": "right",
    "type": "displaced",
    "episode": "initial"
  },
  "suggested_additional_codes": [
    {
      "code": "W19.XXXA",
      "description": "Unspecified fall, initial encounter",
      "reason": "Common external cause for fractures"
    }
  ]
}

### Get current session state
GET /api/v1/coding/sessions/{session_id}

Response: 200 OK
{
  "session_id": "...",
  "status": "in_progress",
  "current_question": {...},
  "answers_so_far": {...},
  "progress": {...}
}

### Go back to previous question
POST /api/v1/coding/sessions/{session_id}/back

Response: 200 OK
{
  "session_id": "...",
  "current_question": {
    "node_id": "...",
    "question_text": "Which part of the femur?",
    ...
  },
  "answers_so_far": {},
  "progress": {
    "current_step": 1,
    "estimated_total": 5,
    "percentage": 20
  }
}

### Abandon session
DELETE /api/v1/coding/sessions/{session_id}

Response: 204 No Content

### List active sessions for user (optional)
GET /api/v1/coding/sessions?status=in_progress

Response: 200 OK
{
  "sessions": [
    {
      "session_id": "...",
      "tree_title": "Femur Fracture Coding",
      "started_at": "2026-02-04T10:30:00Z",
      "progress": {...}
    }
  ]
}
```

### 7.3 Authentication & Rate Limiting

```python
# API Key authentication
@app.middleware("http")
async def authenticate_api_key(request: Request, call_next):
    api_key = request.headers.get("X-API-Key")
    
    if not api_key:
        return JSONResponse(
            status_code=401,
            content={"error": "Missing API key"}
        )
    
    # Validate API key against database
    key_record = await validate_api_key(api_key)
    
    if not key_record:
        return JSONResponse(
            status_code=401,
            content={"error": "Invalid API key"}
        )
    
    # Attach key metadata to request state
    request.state.api_key = key_record
    
    response = await call_next(request)
    return response

# Rate limiting
@app.middleware("http")
async def rate_limit(request: Request, call_next):
    api_key = request.state.api_key
    
    # Check Redis for rate limit counter
    key = f"ratelimit:{api_key.id}:{datetime.now().hour}"
    count = await redis.incr(key)
    await redis.expire(key, 3600)  # 1 hour TTL
    
    if count > api_key.rate_limit:  # e.g., 1000/hour
        return JSONResponse(
            status_code=429,
            content={
                "error": "Rate limit exceeded",
                "limit": api_key.rate_limit,
                "reset_at": (datetime.now() + timedelta(hours=1)).isoformat()
            }
        )
    
    response = await call_next(request)
    response.headers["X-RateLimit-Limit"] = str(api_key.rate_limit)
    response.headers["X-RateLimit-Remaining"] = str(api_key.rate_limit - count)
    
    return response
```

---

## 8. Performance Requirements

### 8.1 Response Time Targets

| Endpoint | Target (p50) | Target (p95) | Target (p99) |
|----------|--------------|--------------|--------------|
| Code search | < 50ms | < 100ms | < 200ms |
| Autocomplete | < 30ms | < 50ms | < 100ms |
| Exact code lookup | < 10ms | < 20ms | < 50ms |
| Single code validation | < 50ms | < 100ms | < 200ms |
| Claim validation (10 codes) | < 200ms | < 500ms | < 1000ms |
| Relationship query | < 50ms | < 100ms | < 200ms |

### 8.2 Throughput Targets

- **Sustained load**: 100 requests/second
- **Peak load**: 500 requests/second (5x sustained)
- **Concurrent users**: 500 simultaneous users

### 8.3 Database Performance

```sql
-- Expected query performance benchmarks

-- Code search by code (exact match)
-- Target: < 5ms
EXPLAIN ANALYZE
SELECT * FROM medical_codes 
WHERE code = 'I21.09' AND code_set_id = ?;
-- Should use: idx_codes_code

-- Full-text search
-- Target: < 20ms
EXPLAIN ANALYZE
SELECT * FROM medical_codes 
WHERE search_vector @@ to_tsquery('pneumonia')
LIMIT 20;
-- Should use: idx_codes_search

-- NCCI edit lookup
-- Target: < 10ms
EXPLAIN ANALYZE
SELECT * FROM ncci_edits
WHERE column_one_code = '99285' 
  AND column_two_code = '99291'
  AND deletion_date IS NULL;
-- Should use: idx_ncci_col1, idx_ncci_col2

-- Relationship query
-- Target: < 10ms
EXPLAIN ANALYZE
SELECT * FROM code_relationships
WHERE source_code_id = ? 
  AND relationship_type = 'excludes1';
-- Should use: idx_relationships_source
```

### 8.4 Caching Strategy

**Three-tier caching:**

```
L1: Application Memory (Python dict)
    - Hot data (most frequent codes)
    - TTL: 5 minutes
    - Size: 10,000 entries

L2: Redis Cache
    - Search results
    - Validation results
    - Code details
    - TTL: 1 hour
    - Size: 1GB

L3: PostgreSQL
    - Source of truth
    - Permanent storage
```

**Cache keys:**
```python
# Search results
f"search:{code_system}:{query}:{filters_hash}"

# Code details
f"code:{code_system}:{version}:{code}"

# Validation results
f"validate:{code}:{context_hash}"

# NCCI edits
f"ncci:{version}:{code1}:{code2}"
```

**Cache invalidation:**
- Invalidate on code set version updates
- Invalidate search cache daily (scheduled job)
- Manual invalidation API endpoint for admins

---

## 9. Data Loading Pipeline

### 9.1 ETL Architecture

```
CMS Source Files → Download → Parse → Transform → Load → Validate → Index
```

### 9.2 Data Loaders

#### 9.2.1 ICD-10-CM Loader

```python
class ICD10CMLoader:
    """
    Loads ICD-10-CM codes from CMS text files.
    
    Source: https://ftp.cdc.gov/pub/Health_Statistics/NCHS/Publications/ICD10CM/
    """
    
    def __init__(self, db_session, code_set_version: str):
        self.db = db_session
        self.version = code_set_version
    
    async def download_source_files(self) -> List[Path]:
        """
        Download ICD-10-CM files from CDC FTP.
        
        Files needed:
        - icd10cm_tabular_2025.xml
        - icd10cm_index_2025.xml
        - icd10cm_codes_2025.txt
        """
        pass
    
    async def parse_tabular_file(self, filepath: Path) -> List[CodeRecord]:
        """
        Parse XML tabular file into structured records.
        
        Extract:
        - Code, description
        - Includes/Excludes notes
        - Code first, Use additional code notes
        - Seven character note
        """
        pass
    
    async def extract_clinical_flags(self, code: str) -> dict:
        """
        Determine MCC/CC/HAC/POA flags from supplemental files.
        
        Uses:
        - CMS MS-DRG definitions
        - HAC list
        - POA exempt list
        """
        pass
    
    async def load_to_database(self, records: List[CodeRecord]):
        """
        Bulk insert records into medical_codes table.
        
        Uses PostgreSQL COPY for performance.
        """
        pass
    
    async def build_relationships(self):
        """
        Parse Excludes1/Excludes2/Includes notes and create
        code_relationships records.
        """
        pass
    
    async def index_to_elasticsearch(self):
        """
        Sync loaded codes to Elasticsearch.
        """
        pass
```

#### 9.2.2 CPT Loader

```python
class CPTLoader:
    """
    Loads CPT codes from AMA files.
    
    Note: CPT codes are copyrighted by AMA and require license.
    """
    
    def __init__(self, db_session, code_set_version: str):
        self.db = db_session
        self.version = code_set_version
    
    async def parse_cpt_file(self, filepath: Path) -> List[CodeRecord]:
        """
        Parse CPT text file.
        
        Format varies (CSV, XML, or proprietary format depending on license).
        """
        pass
    
    async def extract_modifiers(self, code: str) -> List[str]:
        """
        Identify applicable modifiers for CPT code.
        """
        pass
    
    async def extract_clinical_flags(self, code: str) -> dict:
        """
        Extract CPT-specific flags:
        - add_on_code
        - modifier_51_exempt
        - modifier_63_exempt
        - telemedicine_eligible
        - category (Surgery, Medicine, E&M, etc.)
        """
        pass
```

#### 9.2.3 NCCI Edits Loader

```python
class NCCILoader:
    """
    Loads NCCI Procedure-to-Procedure edits from CMS Excel files.
    
    Source: CMS.gov NCCI page (quarterly updates)
    """
    
    def __init__(self, db_session, code_set_version: str):
        self.db = db_session
        self.version = code_set_version
    
    async def download_ncci_files(self, quarter: str) -> List[Path]:
        """
        Download NCCI edit files for given quarter.
        
        Files:
        - Practitioner PTP edits (4 Excel files, split by code range)
        - Hospital Outpatient PTP edits (4 Excel files)
        - MUE edits (practitioner + hospital)
        """
        pass
    
    async def parse_ptp_edits(self, filepath: Path) -> List[NCCIEdit]:
        """
        Parse Excel file into NCCI edit records.
        
        Columns:
        - Column 1 Code
        - Column 2 Code
        - Modifier Indicator (0 or 1)
        - Effective Date
        - Deletion Date
        """
        pass
    
    async def load_to_database(self, edits: List[NCCIEdit]):
        """
        Bulk insert into ncci_edits table.
        
        Handle updates: if edit exists, update dates.
        """
        pass
```

### 9.3 Data Validation Pipeline

```python
class DataValidator:
    """
    Validates loaded data for integrity and completeness.
    """
    
    async def validate_code_set(self, code_set_id: UUID) -> ValidationReport:
        """
        Run all validation checks on a loaded code set.
        """
        report = ValidationReport()
        
        # Check 1: No duplicate codes
        report.add_check(await self.check_duplicates(code_set_id))
        
        # Check 2: All billable codes have descriptions
        report.add_check(await self.check_descriptions(code_set_id))
        
        # Check 3: Relationship targets exist
        report.add_check(await self.check_relationship_integrity(code_set_id))
        
        # Check 4: Age/sex constraints are valid
        report.add_check(await self.check_demographic_constraints(code_set_id))
        
        # Check 5: Clinical flags are valid JSON
        report.add_check(await self.check_clinical_flags(code_set_id))
        
        # Check 6: Compare counts with CMS published totals
        report.add_check(await self.compare_with_cms_totals(code_set_id))
        
        return report
    
    async def check_duplicates(self, code_set_id: UUID) -> CheckResult:
        """
        Ensure no duplicate codes in code set.
        """
        query = """
            SELECT code, COUNT(*) as count
            FROM medical_codes
            WHERE code_set_id = :code_set_id
            GROUP BY code
            HAVING COUNT(*) > 1
        """
        duplicates = await self.db.execute(query, {"code_set_id": code_set_id})
        
        if duplicates:
            return CheckResult(
                passed=False,
                message=f"Found {len(duplicates)} duplicate codes"
            )
        
        return CheckResult(passed=True)
```

### 9.4 Data Update Strategy

**Annual Major Updates** (October 1):
1. Download new code set files
2. Create new `code_sets` record (new version)
3. Load codes into `medical_codes` (linked to new code set)
4. Run validation pipeline
5. If validation passes:
   - Mark new version as active
   - Keep old version for historical lookups
6. Update Elasticsearch index
7. Clear application caches

**Mid-Year Updates** (April 1):
1. Download addendum files
2. Apply incremental changes:
   - Add new codes
   - Mark deleted codes (set `deleted_date`)
   - Update descriptions
3. Re-validate
4. Update search index

---

## 10. Deployment Architecture

### 10.1 Production Deployment (Kubernetes)

```yaml
# kubernetes/deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: encoder-api
spec:
  replicas: 3
  selector:
    matchLabels:
      app: encoder-api
  template:
    metadata:
      labels:
        app: encoder-api
    spec:
      containers:
      - name: api
        image: medcode/encoder-api:latest
        ports:
        - containerPort: 8000
        env:
        - name: DATABASE_URL
          valueFrom:
            secretKeyRef:
              name: encoder-secrets
              key: database-url
        - name: REDIS_URL
          value: "redis://redis:6379"
        - name: ELASTICSEARCH_URL
          value: "http://elasticsearch:9200"
        resources:
          requests:
            memory: "512Mi"
            cpu: "500m"
          limits:
            memory: "2Gi"
            cpu: "2000m"
        livenessProbe:
          httpGet:
            path: /health
            port: 8000
          initialDelaySeconds: 30
          periodSeconds: 10
        readinessProbe:
          httpGet:
            path: /ready
            port: 8000
          initialDelaySeconds: 10
          periodSeconds: 5
---
apiVersion: v1
kind: Service
metadata:
  name: encoder-api
spec:
  selector:
    app: encoder-api
  ports:
  - port: 80
    targetPort: 8000
  type: LoadBalancer
```

### 10.2 Database Deployment

```yaml
# PostgreSQL with replication
apiVersion: v1
kind: StatefulSet
metadata:
  name: postgres
spec:
  serviceName: postgres
  replicas: 3  # Primary + 2 replicas
  selector:
    matchLabels:
      app: postgres
  template:
    spec:
      containers:
      - name: postgres
        image: postgres:16
        ports:
        - containerPort: 5432
        volumeMounts:
        - name: data
          mountPath: /var/lib/postgresql/data
  volumeClaimTemplates:
  - metadata:
      name: data
    spec:
      accessModes: ["ReadWriteOnce"]
      resources:
        requests:
          storage: 100Gi
```

### 10.3 Elasticsearch Cluster

```yaml
apiVersion: elasticsearch.k8s.elastic.co/v1
kind: Elasticsearch
metadata:
  name: encoder-es
spec:
  version: 8.11.0
  nodeSets:
  - name: default
    count: 3
    config:
      node.store.allow_mmap: false
    volumeClaimTemplates:
    - metadata:
        name: elasticsearch-data
      spec:
        accessModes:
        - ReadWriteOnce
        resources:
          requests:
            storage: 50Gi
```

### 10.4 Monitoring & Observability

**Metrics (Prometheus)**:
```python
from prometheus_client import Counter, Histogram, Gauge

# Request metrics
request_count = Counter(
    'encoder_requests_total',
    'Total requests by endpoint',
    ['method', 'endpoint', 'status']
)

request_duration = Histogram(
    'encoder_request_duration_seconds',
    'Request duration',
    ['method', 'endpoint']
)

# Database metrics
db_query_duration = Histogram(
    'encoder_db_query_duration_seconds',
    'Database query duration',
    ['query_type']
)

# Cache metrics
cache_hit_rate = Gauge(
    'encoder_cache_hit_rate',
    'Cache hit rate percentage'
)

# Application metrics
active_code_sets = Gauge(
    'encoder_active_code_sets',
    'Number of active code sets'
)
```

**Logging (Structured JSON)**:
```python
import structlog

logger = structlog.get_logger()

@app.middleware("http")
async def logging_middleware(request: Request, call_next):
    logger.info(
        "request.started",
        method=request.method,
        path=request.url.path,
        client=request.client.host
    )
    
    start_time = time.time()
    response = await call_next(request)
    duration = time.time() - start_time
    
    logger.info(
        "request.completed",
        method=request.method,
        path=request.url.path,
        status=response.status_code,
        duration=duration
    )
    
    return response
```

**Tracing (OpenTelemetry)**:
```python
from opentelemetry import trace
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

tracer = trace.get_tracer(__name__)

FastAPIInstrumentor.instrument_app(app)

@app.get("/api/v1/codes/{system}/{code}")
async def get_code(system: str, code: str):
    with tracer.start_as_current_span("get_code") as span:
        span.set_attribute("code.system", system)
        span.set_attribute("code.code", code)
        
        # Database query
        with tracer.start_as_current_span("db.query.code"):
            result = await db.fetch_code(system, code)
        
        return result
```

---

## 11. Security & Compliance

### 11.1 Security Requirements

**Authentication**:
- API key-based authentication for all endpoints
- OAuth 2.0 support for user authentication (if web UI)
- Role-based access control (RBAC)

**Encryption**:
- TLS 1.3 for all API traffic
- Database encryption at rest (PostgreSQL native encryption)
- Secrets management via HashiCorp Vault or AWS Secrets Manager

**Input Validation**:
- All inputs validated with Pydantic schemas
- SQL injection prevention (parameterized queries via SQLAlchemy)
- XSS prevention (output encoding)
- Rate limiting to prevent abuse

**Audit Logging**:
- All code lookups logged with timestamp, user, query
- All validation requests logged
- All data modifications logged
- Audit logs retained for 7 years (HIPAA requirement)

### 11.2 Compliance Considerations

**HIPAA Compliance** (if handling PHI):
- This encoder does NOT process PHI directly
- Patient demographics (age, sex) are contextual, not identifiable
- No patient names, MRNs, dates of birth stored
- If integrated with EHR: Business Associate Agreement required

**Data Retention**:
- Code set versions retained indefinitely (historical lookups)
- API logs retained for 1 year
- Audit logs retained for 7 years

**Licensing**:
- ICD-10-CM/PCS: Public domain (CMS/WHO)
- CPT: Copyrighted by AMA (requires license)
- NCCI edits: Public domain (CMS)
- MS-DRG logic: Public domain (CMS)

### 11.3 Disaster Recovery

**Backup Strategy**:
- PostgreSQL: Continuous WAL archiving + daily snapshots
- Elasticsearch: Daily snapshots to S3
- Redis: AOF persistence enabled
- Backup retention: 30 days

**Recovery Time Objectives**:
- RTO (Recovery Time Objective): < 1 hour
- RPO (Recovery Point Objective): < 15 minutes

**Failover**:
- Database: Automatic failover to replica (Patroni)
- Application: Load balancer redirects to healthy pods
- Multi-region deployment for geo-redundancy (future)

---

## Appendix A: Glossary

| Term | Definition |
|------|------------|
| **Encoder** | Software tool for searching and validating medical codes |
| **DRG Grouper** | Algorithm that assigns payment category based on codes |
| **CAC** | Computer-Assisted Coding (autonomous code suggestion) |
| **NCCI** | National Correct Coding Initiative (CMS edit rules) |
| **MUE** | Medically Unlikely Edit (unit limits per code) |
| **POA** | Present on Admission indicator (for ICD-10-CM) |
| **MCC** | Major Complication/Comorbidity (affects DRG) |
| **CC** | Complication/Comorbidity (affects DRG) |
| **HAC** | Hospital-Acquired Condition (may not be reimbursed) |

---

## Appendix B: Database Sizing Estimates

| Table | Estimated Rows | Storage |
|-------|----------------|---------|
| `medical_codes` | ~200,000 (all code systems) | 500 MB |
| `code_synonyms` | ~500,000 | 200 MB |
| `code_relationships` | ~1,000,000 | 300 MB |
| `ncci_edits` | ~1,500,000 | 400 MB |
| `validation_rules` | ~100 | < 1 MB |
| `code_hierarchies` | ~5,000 | 10 MB |
| `coding_trees` | ~500 | < 1 MB |
| `coding_tree_nodes` | ~50,000 | 20 MB |
| `coding_tree_edges` | ~150,000 | 30 MB |
| `coding_sessions` | ~100,000 (transient) | 50 MB |
| **Total** | **~3.5M rows** | **~1.6 GB** |

**With indexes**: ~3 GB total database size

**Elasticsearch index**: ~2 GB

**Total storage**: ~5 GB (before user data)

---

## Appendix C: Technology Alternatives Considered

| Component | Chosen | Alternatives Considered | Reason for Choice |
|-----------|--------|------------------------|-------------------|
| Database | PostgreSQL | MySQL, MongoDB | Superior full-text search, JSONB support |
| Search | Elasticsearch | Algolia, Typesense | Open-source, proven at scale |
| Cache | Redis | Memcached | Richer data structures, persistence |
| API Framework | FastAPI | Flask, Django | Modern async support, auto docs |
| ORM | SQLAlchemy | Django ORM, Tortoise | Mature, flexible, excellent docs |

---

## Document Change Log

| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0 | 2026-02-04 | Engineering Team | Initial draft |
| 1.1 | 2026-02-04 | Engineering Team | Added Guided Coding Engine (Section 5) |

---

**END OF SPECIFICATION**
