#!/usr/bin/env bash
set -euo pipefail
mkdir -p reports/policies
[[ -n "${SNYK_TOKEN:-}" ]] || { echo 'Missing SNYK_TOKEN'; exit 2; }
repo_name=${GITHUB_REPOSITORY##*/}
central="$GITHUB_WORKSPACE/central/policies/$repo_name"
local_container="$GITHUB_WORKSPACE/app/reports/policies/container-local.snyk"
empty_container="$RUNNER_TEMP/container-empty.snyk"
printf 'version: v1.25.0\nignore: {}\npatch: {}\n' > "$empty_container"
cp "$empty_container" "$local_container"
# Local policy is deliberately controllable for the comparison, never a real authorization.
expiry=$(date -u -d '+30 days' '+%Y-%m-%dT%H:%M:%S.000Z')
if [[ -n "${SCA_LOCAL_ID:-}" ]]; then
  snyk ignore --id="$SCA_LOCAL_ID" --expiry="$expiry" --reason='LAB ONLY - local exception' --policy-path="$PWD/.snyk"
fi
if [[ -n "${CONTAINER_LOCAL_ID:-}" ]]; then
  snyk ignore --id="$CONTAINER_LOCAL_ID" --expiry="$expiry" --reason='LAB ONLY - local exception' --policy-path="$local_container"
fi
for product in sca container; do
  [[ -f "$central/$product/.snyk" ]] || { echo "Missing central $product policy: $central"; exit 2; }
  cp "$central/$product/.snyk" "reports/policies/$product-central.snyk"
done
cp .snyk reports/policies/sca-local.snyk
cp "$empty_container" reports/policies/container-empty.snyk
# Keep provenance with the evidence. No registry push or deployment.
export POLICY_COMMIT=$(git -C "$GITHUB_WORKSPACE/central" rev-parse HEAD)
export IMAGE_ID=$(docker image inspect "poc-app:$GITHUB_SHA" --format '{{.Id}}')
export CLI_VERSION=$(snyk --version)
python3 - <<'META'
import os,json,hashlib,pathlib
p=pathlib.Path('reports')
keys=['GITHUB_REPOSITORY','GITHUB_SHA','GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT','POLICY_COMMIT','IMAGE_ID','CLI_VERSION']
meta={k:os.environ.get(k) for k in keys}
meta['policy_sha256']={x.name:hashlib.sha256(x.read_bytes()).hexdigest() for x in (p/'policies').glob('*.snyk')}
(p/'metadata.json').write_text(json.dumps(meta,indent=2)+'\n')
META
org=()
[[ -z "${SNYK_ORG:-}" ]] || org=("--org=$SNYK_ORG")
failed=0
scan() {
  local name=$1 rc=0; shift
  echo "::group::$name"
  if snyk "$@" "${org[@]}" --json-file-output="$PWD/reports/$name.json"; then rc=0; else rc=$?; fi
  echo "$rc" > "reports/$name.exit"
  echo "Exit code: $rc"
  echo '::endgroup::'
  if [[ "$rc" != 0 && "$rc" != 1 ]] || [[ ! -s "reports/$name.json" ]]; then failed=1; fi
}
scan sca-baseline test --file=pom.xml --ignore-policy
scan sca-local test --file=pom.xml
scan sca-central test --file=pom.xml --policy-path="$central/sca/.snyk"
# Container does not document --ignore-policy: empty explicit policy is a comparison only.
scan container-baseline container test "poc-app:$GITHUB_SHA" --file=Dockerfile --policy-path="$empty_container"
scan container-local container test "poc-app:$GITHUB_SHA" --file=Dockerfile --policy-path="$local_container"
scan container-central container test "poc-app:$GITHUB_SHA" --file=Dockerfile --policy-path="$central/container/.snyk"
exit "$failed"
