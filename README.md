# DS2022 Data Project 1: Containerized Penguin ETL Pipeline

A Dockerized ETL pipeline that reads the Palmer Penguins CSV, cleans and
validates it, and saves the **average body mass (kg) and penguin count for
each species and island** to a folder on your machine, along with run metrics.

## Architecture

![Architecture diagram: host data/penguins.csv is mounted read-only into the Docker container, where extract, transform and load run; results are written to the host-mounted output folder and persist after the container exits](assets/architecture.svg)

## What the pipeline does

| Stage | Function(s) in `src/penguin_etl/pipeline.py` | Responsibility |
|---|---|---|
| Extract | `extract()` | Read the CSV with every column as text, treating `NA` and blanks as missing. Check that the file exists and all 8 expected columns are present. |
| Transform | `convert_types()` | Convert the measurement columns and `year` to numbers. Unparseable values (e.g. `abc`) become missing and are logged. |
| | `reject_invalid_rows()` | Reject rows where `species`, `island` or `body_mass_g` is missing, or `body_mass_g` ≤ 0. Rows missing only other fields, such as `sex`, are kept. |
| | `add_body_mass_kg()` | Add `body_mass_kg = body_mass_g / 1000`. |
| | `summarize_by_species_island()` | Group by species and island: `penguin_count` and `avg_body_mass_kg` (rounded to 3 decimals), sorted by species, then island. |
| Load | `load()`, `write_metrics()` | Write `penguin_summary.csv` and `run_metrics.json` to the output folder, creating it if needed. |

`main()` parses the command-line options and runs the stages. Any
unrecoverable error (missing file, missing columns, unwritable output) is
logged with context, and the program exits with status 1.

No rows are de-duplicated: the data has no ID column, and two penguins can
legitimately have identical measurements.

## Data source

`data/penguins.csv` is the Palmer Penguins dataset (344 penguins, 8 columns:
`species, island, bill_length_mm, bill_depth_mm, flipper_length_mm,
body_mass_g, sex, year`). Missing values are written as `NA`.

> Horst AM, Hill AP, Gorman KB (2020). *palmerpenguins: Palmer Archipelago
> (Antarctica) penguin data.* R package version 0.1.0.
> https://allisonhorst.github.io/palmerpenguins/ · doi:10.5281/zenodo.3960218

The data were collected by Dr. Kristen Gorman and the Palmer Station Long
Term Ecological Research (LTER) Program and are released under CC0.

`tests/fixtures/penguins_small.csv` is a fixed 7-row test sample. Its first
three rows are taken from the dataset, with one `sex` value changed to `NA`.
The remaining rows are made up to cover specific cases: valid rows, a row
missing only `sex`, a missing body mass, and a non-numeric body mass.

## Requirements and configuration

- **Docker** (Docker Desktop or any engine). Nothing else needs to be
  installed on the host.
- **No environment variables or credentials are required.**
  `.env.example` documents this.
- Command-line options (all optional):

| Option | Default | Meaning |
|---|---|---|
| `--input` | `data/penguins.csv` | Input CSV path (inside the container) |
| `--output-dir` | `output` | Output folder (inside the container, `/app/output`) |
| `--log-level` | `INFO` | `DEBUG`, `INFO`, `WARNING` or `ERROR` |

## Build, run, and test

Run these from the repository root:

```zsh
# 1. Build the image
docker build -t penguin-etl .

# 2. Run the full pipeline on the sample data
docker run --rm -v "$PWD/data:/app/data:ro" -v "$PWD/output:/app/output" penguin-etl

# 3. Run all automated tests inside the container (exit status 0 = all pass, non-zero = a failure)
docker run --rm penguin-etl pytest -v
```

- **The `-v` mounts:** `data/` is mounted read-only as the input.
  `output/` is mounted so the results are saved on your machine and remain
  after the container exits.
- **Windows:** in PowerShell, replace `$PWD` with `${PWD}`.

To pass options, put the full `penguin-etl` command after the image name.
Anything after the image name replaces its default command, so a bare
`--log-level` there won't work. For example, to run on the 7-row test sample:

```zsh
docker run --rm -v "$PWD/output:/app/output" penguin-etl \
  penguin-etl --input tests/fixtures/penguins_small.csv
```

## Run without building (GitHub Container Registry)

The image is published publicly to GHCR with a version tag, for both
`linux/amd64` and `linux/arm64`, so it runs on Intel and Apple Silicon Macs,
Windows, Linux and EC2 without cloning or building anything. In any folder:

```zsh
docker run --rm -v "$PWD/output:/app/output" ghcr.io/jimmyb25/ds2022-data-project-1:v0.1.1
```

The sample data is bundled in the image, and results appear in `./output`.
To run the tests from the published image:

```zsh
docker run --rm ghcr.io/jimmyb25/ds2022-data-project-1:v0.1.1 pytest -v
```

Image page: https://github.com/jimmyb25/DS2022-Data-Project-1/pkgs/container/ds2022-data-project-1

<details>
<summary>How the image was published (maintainer notes)</summary>

```zsh
gh auth refresh -h github.com -s write:packages                       # one time
gh auth token | docker login ghcr.io -u jimmyb25 --password-stdin     # token never printed or stored in the repo
docker buildx build --platform linux/amd64,linux/arm64 \
  -t ghcr.io/jimmyb25/ds2022-data-project-1:v0.1.1 \
  -t ghcr.io/jimmyb25/ds2022-data-project-1:latest --push .
```

The package visibility was then set to **Public** in its GitHub package
settings. The version tag matches `version` in `pyproject.toml`.
</details>

## Cloud run on AWS EC2

The published image was run on an AWS EC2 instance. Evidence (screenshots,
run log and saved output) is in [`evidence/ec2/`](evidence/ec2/).

To reproduce it (AWS Academy Learner Lab, region `us-east-1`):

1. **Launch an instance:**
   - Name: `ds2022-<computing_id>-etl`
   - AMI: **Amazon Linux 2023** (x86_64)
   - Instance type: `t3.micro`
   - Key pair: `vockey`
   - Security group: allow SSH from *My IP* only
2. **Connect** with **EC2 Instance Connect** (in the browser), then run:
   ```bash
   curl -fsSLO https://raw.githubusercontent.com/jimmyb25/DS2022-Data-Project-1/main/scripts/ec2_run.sh
   bash ec2_run.sh
   ```
   [`scripts/ec2_run.sh`](scripts/ec2_run.sh) installs Docker, pulls the
   GHCR image (no build), runs the pipeline with `~/penguin-output` mounted
   as the output folder, and runs the tests. It writes everything, plus the
   instance ID, type, region and CPU architecture, to
   `~/penguin-output/ec2_run.log`.
3. **Copy the evidence back** from your Mac. Download `labsuser.pem` from
   the Learner Lab's *AWS Details* panel first, then:
   ```zsh
   chmod 400 ~/Downloads/labsuser.pem
   scp -i ~/Downloads/labsuser.pem "ec2-user@<public-ip>:~/penguin-output/*" evidence/ec2/
   ```
4. **Terminate the instance** when you're done to avoid charges.

No AWS or GitHub credentials are needed on the instance, because the image
is public.

## Output location and expected result

Results are written to **`output/`** in the repository folder on your
machine (`/app/output` inside the container).

`output/penguin_summary.csv` (a reference copy is in
[`expected/penguin_summary.csv`](expected/penguin_summary.csv)):

| species | island | penguin_count | avg_body_mass_kg |
|---|---|---|---|
| Adelie | Biscoe | 44 | 3.71 |
| Adelie | Dream | 56 | 3.688 |
| Adelie | Torgersen | 51 | 3.706 |
| Chinstrap | Dream | 68 | 3.733 |
| Gentoo | Biscoe | 123 | 5.076 |

`output/run_metrics.json` (example in
[`expected/run_metrics.json`](expected/run_metrics.json);
`elapsed_seconds` varies from run to run):

```json
{
  "input_file": "data/penguins.csv",
  "records_read": 344,
  "records_rejected": 2,
  "records_valid": 342,
  "records_written": 5,
  "elapsed_seconds": 0.0078
}
```

`records_written` is the number of summary rows written to
`penguin_summary.csv`. The same counts and the elapsed time are also logged
at the end of each run.

## Tests

`tests/test_pipeline.py` contains 12 pytest tests with hand-computed
expected values:

| Case | What is checked |
|---|---|
| Extraction | The fixture gives 7 records with the 8 expected columns, and `NA` is read as missing. A missing file and missing columns each raise a clear error. |
| Transformation | Exact numeric conversion; 3750 g → 3.75 kg; exact counts, 3-decimal averages and sort order. |
| Invalid / missing data | `NA` and `abc` body masses are rejected, and a row missing only `sex` is kept. Mass 0, mass −10 and a missing island are rejected. |
| Loading | `penguin_summary.csv` reads back with the expected columns and values. |
| Complete pipeline | On the fixture, `run_pipeline()` writes the expected 3-row summary (Adelie/Biscoe 1 penguin 3.4 kg, Adelie/Torgersen 2 penguins 3.775 kg, Gentoo/Biscoe 2 penguins 5.1 kg) and metrics of 7 read, 2 rejected, 3 written. The command line exits with status 1 for a missing input. |

## Project layout

```
├── Dockerfile              # Image: python:3.12-slim + locked dependencies
├── pyproject.toml, uv.lock # Declared and pinned dependencies (pandas; pytest for tests)
├── src/penguin_etl/        # Pipeline code
├── data/penguins.csv       # Input data
├── tests/                  # pytest suite + fixtures/penguins_small.csv
├── expected/               # Example of the expected output
├── output/                 # Pipeline results (git-ignored, mounted into the container)
├── assets/architecture.svg # Architecture diagram
├── scripts/ec2_run.sh      # Runs the published image on EC2 and saves evidence
├── evidence/ec2/           # EC2 run screenshots, log, and saved output
├── .env.example            # Configuration documentation (no variables required)
└── LICENSE                 # MIT
```

## Extra credit

| Item | Where |
|---|---|
| Run metrics: records read, rejected and written, plus elapsed time | Logged at the end of every run and saved to `output/run_metrics.json` ([example](expected/run_metrics.json)) |
| Image published to GHCR with a version tag (`v0.1.1`) | [Run without building](#run-without-building-github-container-registry) |
| Successful cloud run on AWS EC2, with evidence | [Cloud run on AWS EC2](#cloud-run-on-aws-ec2) · [`evidence/ec2/`](evidence/ec2/) |

## Credits

- **Data:** Palmer Penguins, by Horst, Hill & Gorman (see
  [Data source](#data-source)).
- **Libraries and tools:** [pandas](https://pandas.pydata.org/),
  [pytest](https://pytest.org/), [uv](https://docs.astral.sh/uv/), and
  the `python:3.12-slim` Docker image.
- **AI assistance:** developed with help from Claude (Anthropic), as
  permitted for this course.
- **Code:** © 2026 Jimmy Brown, released under the [MIT License](LICENSE).
