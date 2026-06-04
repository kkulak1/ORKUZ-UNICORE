#!/bin/bash

echo "Wysyłam job przez curl (natywne API UNICORE)..."

SCRIPT_DATA=$(base64 -w 0 monte_carlo.py)

RESPONSE=$(curl -s -k -u demouser:test123 \
  -X POST \
  -H "Content-Type: application/json" \
  -H "Accept: application/json" \
  -d "{
    \"Executable\": \"python3\",
    \"Arguments\": [\"monte_carlo.py\"],
    \"Imports\": [{
      \"From\": \"inline://dummy\",
      \"To\": \"monte_carlo.py\",
      \"Data\": \"$SCRIPT_DATA\"
    }]
  }" \
  https://localhost:8080/DEMO-SITE/rest/core/jobs)

echo "Odpowiedź: $RESPONSE"
JOB_URL=$(echo $RESPONSE | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('_links',{}).get('self',{}).get('href','brak'))")
echo "Job URL: $JOB_URL"
