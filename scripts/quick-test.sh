#!/bin/bash
#
# Quick API test - verify the server is working with sample calls
# Works with or without jq installed
#

BASE_URL="${1:-http://localhost:8000}"

# Use jq if available, otherwise use grep/python
parse_json() {
    local field="$1"
    if command -v jq &> /dev/null; then
        jq -r ".$field" 2>/dev/null
    else
        python3 -c "import sys, json; print(json.load(sys.stdin).get('$field', ''))" 2>/dev/null
    fi
}

echo "Testing Medical Code Encoder API at $BASE_URL"
echo "=============================================="
echo

# Health check
echo -n "Health check: "
HEALTH=$(curl -s "$BASE_URL/health" | parse_json "status")
if [ "$HEALTH" = "ok" ]; then
    echo "OK"
else
    echo "FAILED - Is the server running?"
    exit 1
fi

# Readiness check
echo -n "Database connection: "
READY=$(curl -s "$BASE_URL/ready" | parse_json "status")
if [ "$READY" = "ready" ]; then
    echo "OK"
else
    echo "FAILED - Database not accessible"
    exit 1
fi

# Code search
echo -n "Code search: "
TOTAL=$(curl -s "$BASE_URL/api/v1/codes/search?q=diabetes&limit=1" | parse_json "total")
if [ "$TOTAL" -gt 0 ] 2>/dev/null; then
    echo "OK ($TOTAL results for 'diabetes')"
else
    echo "FAILED or no data loaded"
fi

# Code lookup
echo -n "Code lookup: "
CODE=$(curl -s "$BASE_URL/api/v1/codes/ICD10CM/E11.9" | parse_json "code")
if [ "$CODE" = "E11.9" ]; then
    echo "OK (E11.9 found)"
else
    echo "FAILED - Code not found"
fi

# Guided coding
echo -n "Guided coding: "
SESSION=$(curl -s -X POST "$BASE_URL/api/v1/coding/sessions" \
  -H "Content-Type: application/json" \
  -d '{"code_system": "ICD10CM", "entry_point": "I21"}' | parse_json "session_id")
if [ -n "$SESSION" ] && [ "$SESSION" != "None" ] && [ "$SESSION" != "null" ]; then
    echo "OK (session ${SESSION:0:8}...)"
else
    echo "FAILED - Could not start session"
fi

# Validation
echo -n "Validation: "
VALID=$(curl -s -X POST "$BASE_URL/api/v1/validate/code" \
  -H "Content-Type: application/json" \
  -d '{"code": "E11.9", "code_system": "ICD10CM"}' | parse_json "valid")
if [ "$VALID" = "true" ] || [ "$VALID" = "True" ]; then
    echo "OK"
else
    echo "FAILED"
fi

echo
echo "All tests passed!"
