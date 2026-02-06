#!/bin/bash
#
# Medical Code Encoder API - Usage Examples
#
# Prerequisites:
#   1. Start services: docker compose up -d
#   2. Run migrations: alembic upgrade head
#   3. Load data: python -m app.scripts.load_icd10cm --file data/icd10cm-codes-2026.txt --version FY2026
#   4. Build trees: python -m app.scripts.build_coding_trees
#
# Requires: curl, jq (optional, falls back to python3)
#

BASE_URL="${1:-http://localhost:8000}"

# Use jq if available, otherwise use python
pretty_json() {
    if command -v jq &> /dev/null; then
        jq
    else
        python3 -m json.tool
    fi
}

parse_json() {
    local field="$1"
    if command -v jq &> /dev/null; then
        jq -r ".$field" 2>/dev/null
    else
        python3 -c "import sys, json; print(json.load(sys.stdin).get('$field', ''))" 2>/dev/null
    fi
}

# Colors for output
GREEN='\033[0;32m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

echo -e "${BLUE}Medical Code Encoder API Examples${NC}"
echo -e "${BLUE}Base URL: $BASE_URL${NC}\n"

# =============================================================================
# HEALTH CHECKS
# =============================================================================
echo -e "${GREEN}=== Health Checks ===${NC}\n"

echo "# Basic health check"
echo "curl -s \$BASE_URL/health"
curl -s $BASE_URL/health | pretty_json
echo

echo "# Readiness check (verifies database connection)"
echo "curl -s \$BASE_URL/ready"
curl -s $BASE_URL/ready | pretty_json
echo

# =============================================================================
# CODE SEARCH
# =============================================================================
echo -e "${GREEN}=== Code Search ===${NC}\n"

echo "# Search for 'diabetes' codes"
echo 'curl -s "$BASE_URL/api/v1/codes/search?q=diabetes&limit=5"'
curl -s "$BASE_URL/api/v1/codes/search?q=diabetes&limit=5" | pretty_json
echo

echo "# Search for 'pneumonia' - billable codes only"
echo 'curl -s "$BASE_URL/api/v1/codes/search?q=pneumonia&billable_only=true&limit=5"'
curl -s "$BASE_URL/api/v1/codes/search?q=pneumonia&billable_only=true&limit=5" | pretty_json
echo

echo "# Search with category filter (J = Respiratory)"
echo 'curl -s "$BASE_URL/api/v1/codes/search?q=infection&category=J&limit=5"'
curl -s "$BASE_URL/api/v1/codes/search?q=infection&category=J&limit=5" | pretty_json
echo

echo "# Pagination example"
echo 'curl -s "$BASE_URL/api/v1/codes/search?q=fracture&limit=5&offset=10"'
curl -s "$BASE_URL/api/v1/codes/search?q=fracture&limit=5&offset=10" | pretty_json
echo

# =============================================================================
# AUTOCOMPLETE
# =============================================================================
echo -e "${GREEN}=== Autocomplete ===${NC}\n"

echo "# Autocomplete for 'diab'"
echo 'curl -s "$BASE_URL/api/v1/codes/autocomplete?q=diab&limit=5"'
curl -s "$BASE_URL/api/v1/codes/autocomplete?q=diab&limit=5" | pretty_json
echo

echo "# Autocomplete for 'myocard'"
echo 'curl -s "$BASE_URL/api/v1/codes/autocomplete?q=myocard&limit=5"'
curl -s "$BASE_URL/api/v1/codes/autocomplete?q=myocard&limit=5" | pretty_json
echo

# =============================================================================
# CODE LOOKUP
# =============================================================================
echo -e "${GREEN}=== Code Lookup ===${NC}\n"

echo "# Get specific code (E11.9 - Type 2 diabetes without complications)"
echo 'curl -s "$BASE_URL/api/v1/codes/ICD10CM/E11.9"'
curl -s "$BASE_URL/api/v1/codes/ICD10CM/E11.9" | pretty_json
echo

echo "# Get specific code (I21.4 - NSTEMI)"
echo 'curl -s "$BASE_URL/api/v1/codes/ICD10CM/I21.4"'
curl -s "$BASE_URL/api/v1/codes/ICD10CM/I21.4" | pretty_json
echo

echo "# Get code with specific version"
echo 'curl -s "$BASE_URL/api/v1/codes/ICD10CM/J18.9?version=FY2026"'
curl -s "$BASE_URL/api/v1/codes/ICD10CM/J18.9?version=FY2026" | pretty_json
echo

# =============================================================================
# CODE VERSIONS
# =============================================================================
echo -e "${GREEN}=== Code Versions ===${NC}\n"

echo "# List available ICD-10-CM versions"
echo 'curl -s "$BASE_URL/api/v1/versions/ICD10CM"'
curl -s "$BASE_URL/api/v1/versions/ICD10CM" | pretty_json
echo

# =============================================================================
# RELATED CODES
# =============================================================================
echo -e "${GREEN}=== Related Codes ===${NC}\n"

echo "# Get codes related to E11 (Type 2 diabetes)"
echo 'curl -s "$BASE_URL/api/v1/codes/ICD10CM/E11/related"'
curl -s "$BASE_URL/api/v1/codes/ICD10CM/E11/related" | pretty_json
echo

# =============================================================================
# CODE HIERARCHY
# =============================================================================
echo -e "${GREEN}=== Code Hierarchy ===${NC}\n"

echo "# Get top-level hierarchy for ICD-10-CM"
echo 'curl -s "$BASE_URL/api/v1/codes/ICD10CM/hierarchy"'
curl -s "$BASE_URL/api/v1/codes/ICD10CM/hierarchy" | pretty_json
echo

# =============================================================================
# GUIDED CODING - Complete Workflow
# =============================================================================
echo -e "${GREEN}=== Guided Coding - Myocardial Infarction (I21) ===${NC}\n"

echo "# Step 1: Start a guided coding session for heart attack (I21)"
echo 'curl -s -X POST "$BASE_URL/api/v1/coding/sessions" \'
echo '  -H "Content-Type: application/json" \'
echo '  -d '\''{"code_system": "ICD10CM", "entry_point": "I21"}'\'''
RESPONSE=$(curl -s -X POST "$BASE_URL/api/v1/coding/sessions" \
  -H "Content-Type: application/json" \
  -d '{"code_system": "ICD10CM", "entry_point": "I21"}')
echo "$RESPONSE" | pretty_json
SESSION_ID=$(echo "$RESPONSE" | parse_json "session_id")
echo

if [ -n "$SESSION_ID" ] && [ "$SESSION_ID" != "null" ] && [ "$SESSION_ID" != "None" ]; then
    echo "# Step 2: Answer first question - selecting 'STEMI'"
    echo "curl -s -X POST \"\$BASE_URL/api/v1/coding/sessions/$SESSION_ID/answer\" \\"
    echo '  -H "Content-Type: application/json" \'
    echo '  -d '\''{"answer": "stemi"}'\'''
    RESPONSE=$(curl -s -X POST "$BASE_URL/api/v1/coding/sessions/$SESSION_ID/answer" \
      -H "Content-Type: application/json" \
      -d '{"answer": "stemi"}')
    echo "$RESPONSE" | pretty_json
    echo

    echo "# Step 3: Answer second question - selecting 'Anterior wall'"
    echo "curl -s -X POST \"\$BASE_URL/api/v1/coding/sessions/$SESSION_ID/answer\" \\"
    echo '  -H "Content-Type: application/json" \'
    echo '  -d '\''{"answer": "anterior"}'\'''
    RESPONSE=$(curl -s -X POST "$BASE_URL/api/v1/coding/sessions/$SESSION_ID/answer" \
      -H "Content-Type: application/json" \
      -d '{"answer": "anterior"}')
    echo "$RESPONSE" | pretty_json
    echo

    echo "# Get current session state"
    echo "curl -s \"\$BASE_URL/api/v1/coding/sessions/$SESSION_ID\""
    curl -s "$BASE_URL/api/v1/coding/sessions/$SESSION_ID" | pretty_json
    echo

    echo "# Go back to previous question"
    echo "curl -s -X POST \"\$BASE_URL/api/v1/coding/sessions/$SESSION_ID/back\""
    curl -s -X POST "$BASE_URL/api/v1/coding/sessions/$SESSION_ID/back" | pretty_json
    echo
fi

echo -e "${GREEN}=== Guided Coding - Pneumonia (J18) ===${NC}\n"

echo "# Start a pneumonia coding session"
echo 'curl -s -X POST "$BASE_URL/api/v1/coding/sessions" \'
echo '  -H "Content-Type: application/json" \'
echo '  -d '\''{"code_system": "ICD10CM", "entry_point": "J18"}'\'''
RESPONSE=$(curl -s -X POST "$BASE_URL/api/v1/coding/sessions" \
  -H "Content-Type: application/json" \
  -d '{"code_system": "ICD10CM", "entry_point": "J18"}')
echo "$RESPONSE" | pretty_json
SESSION_ID=$(echo "$RESPONSE" | parse_json "session_id")
echo

if [ -n "$SESSION_ID" ] && [ "$SESSION_ID" != "null" ] && [ "$SESSION_ID" != "None" ]; then
    echo "# Answer: organism unspecified"
    RESPONSE=$(curl -s -X POST "$BASE_URL/api/v1/coding/sessions/$SESSION_ID/answer" \
      -H "Content-Type: application/json" \
      -d '{"answer": "unspecified"}')
    echo "$RESPONSE" | pretty_json
    echo

    echo "# Answer: lobar pneumonia -> reaches terminal code J18.1"
    RESPONSE=$(curl -s -X POST "$BASE_URL/api/v1/coding/sessions/$SESSION_ID/answer" \
      -H "Content-Type: application/json" \
      -d '{"answer": "lobar"}')
    echo "$RESPONSE" | pretty_json
    echo
fi

# =============================================================================
# CODE VALIDATION
# =============================================================================
echo -e "${GREEN}=== Code Validation ===${NC}\n"

echo "# Validate a code exists"
echo 'curl -s -X POST "$BASE_URL/api/v1/validate/code" \'
echo '  -H "Content-Type: application/json" \'
echo '  -d '\''{"code": "E11.9", "code_system": "ICD10CM"}'\'''
curl -s -X POST "$BASE_URL/api/v1/validate/code" \
  -H "Content-Type: application/json" \
  -d '{"code": "E11.9", "code_system": "ICD10CM"}' | pretty_json
echo

echo "# Validate with patient context (age/sex)"
echo 'curl -s -X POST "$BASE_URL/api/v1/validate/code" \'
echo '  -H "Content-Type: application/json" \'
echo '  -d '\''{"code": "O80", "code_system": "ICD10CM", "context": {"patient_age": 25, "patient_sex": "F"}}'\'''
curl -s -X POST "$BASE_URL/api/v1/validate/code" \
  -H "Content-Type: application/json" \
  -d '{"code": "O80", "code_system": "ICD10CM", "context": {"patient_age": 25, "patient_sex": "F"}}' | pretty_json
echo

echo "# Validate an invalid/non-existent code"
echo 'curl -s -X POST "$BASE_URL/api/v1/validate/code" \'
echo '  -H "Content-Type: application/json" \'
echo '  -d '\''{"code": "INVALID", "code_system": "ICD10CM"}'\'''
curl -s -X POST "$BASE_URL/api/v1/validate/code" \
  -H "Content-Type: application/json" \
  -d '{"code": "INVALID", "code_system": "ICD10CM"}' | pretty_json
echo

echo -e "${BLUE}=== Examples Complete ===${NC}"
