#!/usr/bin/env bash
# Run the published penguin ETL image on an AWS EC2 instance (Amazon Linux 2023)
# and save the pipeline output plus a full run log as evidence.
#
# Usage: bash ec2_run.sh [image] [output_dir]
#   image       default: ghcr.io/jimmyb25/ds2022-data-project-1:v0.1.1
#   output_dir  default: $HOME/penguin-output
set -euo pipefail

if [[ $# -gt 2 ]]; then
  echo "Usage: bash $0 [image] [output_dir]" >&2
  exit 1
fi

IMAGE="${1:-ghcr.io/jimmyb25/ds2022-data-project-1:v0.1.1}"
OUTPUT_DIR="${2:-$HOME/penguin-output}"
LOG_FILE="$OUTPUT_DIR/ec2_run.log"

# Reads one EC2 metadata field so the log proves where the run happened.
# Amazon Linux 2023 requires an IMDSv2 session token for metadata requests.
instance_metadata() {
  local token
  token="$(curl -sf -m 2 -X PUT "http://169.254.169.254/latest/api/token" \
    -H "X-aws-ec2-metadata-token-ttl-seconds: 60")" || { echo "unavailable"; return; }
  curl -sf -m 2 -H "X-aws-ec2-metadata-token: $token" \
    "http://169.254.169.254/latest/meta-data/$1" || echo "unavailable"
}

# Install Docker only if missing, so reruns are quick.
if ! command -v docker >/dev/null 2>&1; then
  echo "Installing Docker..."
  sudo dnf install -y docker
fi
sudo systemctl start docker

mkdir -p "$OUTPUT_DIR"

{
  echo "=== EC2 host"
  echo "date (UTC):     $(date -u '+%Y-%m-%d %H:%M:%S')"
  echo "instance id:    $(instance_metadata instance-id)"
  echo "instance type:  $(instance_metadata instance-type)"
  echo "region:         $(instance_metadata placement/region)"
  echo "architecture:   $(uname -m)"
  echo "docker:         $(sudo docker --version)"

  echo; echo "=== Pull $IMAGE (no build)"
  sudo docker pull "$IMAGE"

  echo; echo "=== Run pipeline (output mounted at $OUTPUT_DIR)"
  sudo docker run --rm -v "$OUTPUT_DIR:/app/output" "$IMAGE"

  echo; echo "=== Run tests inside the container"
  sudo docker run --rm "$IMAGE" pytest -v

  echo; echo "=== Saved output on the EC2 host"
  ls -l "$OUTPUT_DIR"
  echo; cat "$OUTPUT_DIR/penguin_summary.csv"
  echo; cat "$OUTPUT_DIR/run_metrics.json"
} 2>&1 | tee "$LOG_FILE"

echo
echo "Done. Evidence saved in $OUTPUT_DIR (log: $LOG_FILE)"
