#!/usr/bin/env bash
# Solo per l'istanza temporanea appena creata dal job, con database vuoto.
set -euo pipefail
umask 077
export SONAR_HOST_URL=http://127.0.0.1:19000
export NO_PROXY=127.0.0.1
export no_proxy=127.0.0.1
out=dist/sonar
mkdir -p "$out"
for attempt in {1..180}; do
    if curl -fsS --max-time 3 "$SONAR_HOST_URL/api/system/status" 2>/dev/null |
        jq -e '.status == "UP"' >/dev/null; then
        break
    fi
    sleep 2
done
curl -fsS "$SONAR_HOST_URL/api/system/status" | jq -e '.status == "UP"'
password="Sq1-$(openssl rand -hex 24)"
curl -fsS -u admin:admin -d "login=admin&previousPassword=admin&password=$password" \
    "$SONAR_HOST_URL/api/users/change_password"
token=$(curl -fsS -u "admin:$password" -d 'name=scan' \
    "$SONAR_HOST_URL/api/user_tokens/generate" | jq -er '.token')
unset password

api() {
    curl --fail --silent --show-error --max-time 30 -u "$token:" "$SONAR_HOST_URL/api/$1"
}

# Svuota le variabili CI solo nello scanner. L'istanza effimera analizza
# un singolo albero e non necessita di decorazione PR o credenziali GitHub.
env -u GITHUB_ACTIONS -u GITHUB_EVENT_NAME SONAR_TOKEN="$token" \
    sonar-scanner -Dsonar.scanner.skipJreProvisioning=true \
    -Dsonar.scm.disabled=true -Dsonar.working.directory="$PWD/$out/work"
task=$(sed -n 's/^ceTaskId=//p' "$out/work/report-task.txt")
test -n "$task"
for attempt in {1..90}; do
    result=$(api "ce/task?id=$task")
    case $(jq -r '.task.status' <<< "$result") in
        SUCCESS) break ;;
        FAILED|CANCELED) jq '.task.errorMessage' <<< "$result"; exit 1 ;;
    esac
    sleep 2
done
jq -e '.task.status == "SUCCESS"' <<< "$result"
api 'qualitygates/project_status?projectKey=tidashboard' > "$out/gate.json"
api 'measures/component?component=tidashboard&metricKeys=ncloc,files,bugs,vulnerabilities,code_smells,security_hotspots,duplicated_lines_density' > "$out/measures.json"
api 'plugins/installed' | jq -e '.plugins[] | select(.key=="python") | {name,version}' > "$out/python.json"

collect() {
    local name=$1 query=$2 page=1 response
    while true; do
        response=$(api "$name/search?$query&ps=100&p=$page")
        jq -c --arg name "$name" '.[$name][]' <<< "$response"
        if jq -e '.paging.pageIndex * .paging.pageSize >= .paging.total' <<< "$response" >/dev/null; then
            break
        fi
        ((page+=1))
    done
}
collect issues 'components=tidashboard&resolved=false' > "$out/issues.jsonl"
collect hotspots 'project=tidashboard' > "$out/hotspots.jsonl"
jq '.component.measures' "$out/measures.json"
jq '.projectStatus.status' "$out/gate.json"
if [[ -n ${GITHUB_STEP_SUMMARY:-} ]]; then
    {
        echo '### SonarPython · analisi completa'
        echo 'Istanza temporanea senza cronologia. Il gate sul nuovo codice non è vincolante.'
        echo
        echo '| Metrica | Valore |'
        echo '|---|---:|'
        jq -r '.component.measures[] | "| " + .metric + " | " + .value + " |"' "$out/measures.json"
    } >> "$GITHUB_STEP_SUMMARY"
fi
