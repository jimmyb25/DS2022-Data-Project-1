# EC2 run evidence

Evidence that the published GHCR image (`ghcr.io/jimmyb25/ds2022-data-project-1:v0.1.1`)
ran successfully on an AWS EC2 instance (us-east-1). See the
[Cloud run on AWS EC2](../../README.md#cloud-run-on-aws-ec2) section for how it was produced.

| File | What it shows |
|---|---|
| `ec2_run.log` | Full log from `scripts/ec2_run.sh`: the instance ID, type, region and architecture; the image pull (no build); the pipeline run; and the passing tests |
| `penguin_summary.csv` | Output saved on the EC2 host (matches `expected/penguin_summary.csv`) |
| `run_metrics.json` | Run metrics saved on the EC2 host |
| `01-instance-running.png` | EC2 console showing the running instance (name, region, type) |
| `02a-host-and-pull.png` | Terminal showing the EC2 host details (instance ID, `t3.micro`, `us-east-1`, `x86_64`) and the image pull from GHCR |
| `02b-pipeline-run.png` | Terminal showing the pull completing (digest `sha256:3267aad0…`, the published `v0.1.1`) and the pipeline run |
| `03-tests-pass.png` | Terminal showing the tests passing inside the container on EC2 |
