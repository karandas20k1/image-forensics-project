# Image Forensics Workbench

A local-first, research-oriented app for cataloging and comparing image collections. It includes pixel-difference maps, experimental manipulation-model heatmaps, and tentative common-object change suggestions. These outputs are review aids, not proof of manipulation or authenticity.

## Requirements

- Python 3.11 or later
- MongoDB Atlas account and cluster
- Windows, macOS, or Linux

## Install and run (Windows PowerShell)

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

Open <http://127.0.0.1:8000>. API documentation is at <http://127.0.0.1:8000/docs>.
Configure the Atlas connection string in `.env` before launching the app.

## Install and run (macOS/Linux)

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

## MongoDB Atlas configuration

The app stores records in MongoDB Atlas. For the existing project database,
use `MONGODB_DATABASE=image_forgery_detection` so the migrated accounts remain
available. Copy `.env.example` to `.env`, set `MONGODB_URI` to the Atlas
connection string, and set the database name. The app loads `.env` at startup;
the real `.env` file is ignored by Git.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

In Atlas, create a database user with `readWrite` access to the selected
database and allow the IP address of the machine running this app under
Network Access. URL-encode any special characters in the database user's
password before putting it in the connection string. Never commit or share
the real `.env` file. Existing SQLite accounts were migrated to Atlas; SQLite
image/session records and local files were not automatically migrated. The old
`storage/forensics.sqlite3` file is left untouched.

Install the development test dependencies and run the test suite:

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

## Configuration

File storage defaults to `./storage` and is created on startup. Set
`FORENSICS_DATA_DIR` to move it. Defaults allow at most 50 images per session,
20 MB per image, and 40 megapixels per image. Override with
`FORENSICS_MAX_IMAGES`, `FORENSICS_MAX_UPLOAD_MB`, and
`FORENSICS_MAX_IMAGE_PIXELS`. Originals, thumbnails, and comparison files
are stored on the application filesystem; MongoDB stores their metadata.

The app supports public signup and authenticated accounts. New sessions and
their images/results are restricted to their owner; administrators can access
all sessions. Existing Atlas sessions without an owner are admin-only. The
API does not expose original-file downloads. Set `SESSION_COOKIE_SECURE=true`
when serving over HTTPS. Public deployment still requires protecting the
MongoDB credential, configuring Atlas Network Access, and monitoring storage
and service costs.

## Deploy to Render

The included [render.yaml](./render.yaml) creates a Docker web service on
Render's Free plan. No paid disk or service plan is configured. This is for
demonstration only: the service spins down after inactivity, and its local
files are lost when it spins down, restarts, or redeploys. MongoDB records
remain in Atlas, but uploaded originals, thumbnails, and comparison files do
not; old sessions may therefore refer to files that are no longer available.
Free-tier resource limits may also make model inference slow or cause it to
fail.

1. Push this repository to GitHub and create a Render Blueprint from it.
2. Set the secret `MONGODB_URI` to the Atlas connection string. Keep
   `MONGODB_DATABASE=image_forgery_detection` to use the existing accounts.
3. In Atlas Network Access, allow the Render service's outbound IP addresses.
   Do not put database credentials in the repository or in image files.
4. If the optional Supabase reference library is used, set `SUPABASE_URL` and
   `SUPABASE_SERVICE_ROLE_KEY` as Render secrets. The reference bucket defaults
   to `official-images`.
5. Deploy and wait for the Render health check at `/healthz` to pass. After a
   cold start, the first request can take about a minute while the service
   starts. The
   Docker image installs Tesseract with English, Hindi, and Assamese data and
   downloads the object-detector weights during the build. PyTorch runs on CPU.

New users can register from the sign-in page. To create an administrator, use
the Render service Shell and run `python -m app.admin_accounts <username>`;
the command prompts for a password without echoing it. Do not expose the admin
provisioning shell or its environment.

## Possible object changes

Image comparisons also use a pretrained Faster R-CNN object detector to look
for common COCO object categories that appear in only one of two aligned
photos. It does not require training. The app does not download the pretrained
weights at request time: the Docker build caches them, while local runs need
them cached beforehand. These are
tentative suggestions only: camera angle, cropping, lighting, occlusion, or
missed detections can make an object appear added or missing, and uncommon or
small objects may not be recognized.

## API

- `GET /healthz` — public Render health check (pings MongoDB)
- `POST /api/sessions` with `{"name":"Case 01"}` — create a session
- `GET /api/sessions` — list sessions for the signed-in user
- `POST /api/sessions/{id}/images` — upload multiple `files` fields
- `GET /api/sessions/{id}/images` — list image metadata
- `GET /api/sessions/{id}/audit` — view the session audit trail
- `GET /api/images/{id}/thumbnail` — view an authenticated thumbnail
- `POST /api/sessions/{id}/compare` — compare two uploaded images

All API routes except `/healthz` require a signed-in account.

Accepted decoded formats: JPEG, PNG, WebP, TIFF, and BMP. Uploads are checked by Pillow's decoder rather than trusting the filename or declared MIME type. SHA-256 is computed from the exact original uploaded bytes. A digest establishes integrity relative to the recorded digest; it does not establish provenance or authenticity.

## Tests

```powershell
python -m pytest -q
```

## Train the manipulation U-Net

The training script accepts one or more dataset roots. Each root must contain
edited images with corresponding `_mask.png` files and untouched examples
named `_orig.*`. The new default output is a research-only v4 checkpoint; it
does not overwrite the v3 baseline.

```powershell
python -m pip install -r requirements.txt
python prepare_misd_training.py --archive "C:\datasets\MISD_Dataset.zip" --output "work\misd_development"
python train_manipulation.py --dataset "C:\datasets\IMD2020" --dataset "work\misd_development" --output "models\manipulation_unet_research_v4.pth" --device cpu
```

The script uses a source-folder-level 80/10/10 split, includes `_orig` images as
untouched examples, samples training crops around annotated regions, weights
positive pixels, hashes the paired data manifests, and saves the best
validation checkpoint. Repeat `--dataset` to combine datasets. The MISD
preparer verifies the published archive checksum, preserves original image
bytes, exact-matches and validates masks, unions component masks, and groups
source-linked images before splitting. It excludes unmatched splices and
includes their filenames when building source groups to prevent leakage.
Training remains development-only; the unused 10% partition is not an
independent test. The script can use `--device directml`, `--device cuda`, or
`--device cpu`.

For development diagnostics, calibrate the review threshold on the validation
split and inspect the unused source-group split. Neither split is an
independent final test:

```powershell
python evaluate_manipulation.py --dataset "C:\datasets\IMD2020" --dataset "work\misd_development" --checkpoint "models\manipulation_unet_research_v4.pth" --device cpu --report "models\manipulation_unet_research_v4.evaluation.json"
```

This writes the specified v4 report, including threshold metrics,
source-group bootstrap intervals, source-folder splits,
and hashes of the evaluated data and model weights. It reports three
validation-calibrated modes: balanced pixel Dice, highest recall subject to a
minimum precision and recall (both default 0.80), and highest precision under
the same minimums. Guardrails can be changed with `--minimum-precision` and
`--minimum-recall`; a mode is reported unavailable if validation cannot meet
both.

For a genuinely separate benchmark, use the test-only mode after checking its
provenance, license, source-group separation, and overlap with all training
data. The root must use the same `_mask.png` and `_orig.*` naming convention.
This mode evaluates every pair at the checkpoint's saved threshold; it does
not calibrate a threshold or split the benchmark:

```powershell
python evaluate_manipulation.py --dataset "work\external_test" --checkpoint "models\manipulation_unet_research_v4.pth" --device cpu --external-test-only --assert-independent-external --external-dataset-name "External benchmark name" --external-license "Applicable license" --external-source "https://example.org/dataset" --report "models\manipulation_unet_research_v4.external-evaluation.json"
```

Only use `--assert-independent-external` after verifying that the benchmark
was not used for training, model selection, or threshold tuning. The report
records the fixed threshold, checkpoint and data hashes, and source-group
bootstrap intervals. One external benchmark still cannot establish broad
forensic reliability.

Thresholds are selected on validation data. The final 10% partition is
development-only and exploratory: IMD2020's internal split has been reused,
and MISD is now used for development. It is not an independent test. The
application loads the existing v4 checkpoint for each new image comparison
without requiring additional training or a demo environment setting. Its
heatmap is labeled experimental in the UI:

```powershell
python -m uvicorn app.main:app --reload
```

V4 also failed an independent CSI-IMD evaluation at its unchanged 0.50
threshold: pixel precision was 18.46%, pixel recall 1.05%, pixel Dice 1.99%,
and 80.45% (107/133) of authentic images received at least one highlight. Source-group
bootstrap 95% intervals were 12.88–26.07% precision, 0.76–1.40% recall,
1.44–2.61% Dice, and 73.68–87.22% authentic-image false-alert rate. The
evaluation report is
`models/manipulation_unet_research_v4.csi-imd-evaluation.json`.

The evaluation used 133 of the archive's 200 source groups (665 manipulated
images and 133 pristine images). We excluded the other 67 groups because
image, mask, and source dimensions did not match; masks were not resized. The
downloaded archive contains 200 pristine source images, despite the repository
summary describing 1,000. The included images had exact dimension matches;
99.5% of included edited images had mean absolute error at most 5 outside the
annotated masks when compared with their pristine sources. No exact SHA-256
matches or perceptual-hash matches (Hamming distance <= 6) were found among
5,523 images indexed from the model's IMD2020 and MISD training data. CSI-IMD
covers synthetic Stable-Diffusion edits and is licensed for noncommercial
academic research; it cannot establish performance on all manipulation types.

The model remains experimental and is not reliable for forensic decisions.
Its heatmaps are review cues, not probabilities, proof of manipulation, or an
authenticity verdict. When inference is available, the result card shows the
reference and compared images, checkpoint and threshold, overlay/heatmap views,
opacity and zoom controls, and a downloadable comparison-review image.
For faster CPU inference, the native-resolution model downsamples images whose
longest side exceeds 2,048 pixels; its heatmap is resized to the original
dimensions for display, so localization detail may be reduced. GPU inference
and pixel-difference comparison continue to use the original image resolution.

The v4 development run used 2,799 training pairs and 267 validation pairs;
the best patch-level validation checkpoint was epoch 10 of 15. Full-resolution
development results are in
`models/manipulation_unet_research_v4.evaluation.json`. Validation selected
threshold 0.30, but its clean-image false-alert rate was 96.3%, and no
threshold met the minimum 80% pixel precision and recall guardrails. On the
unused development partition, at threshold 0.50, pixel precision/recall/Dice
were 19.45%/10.93%/14.00%, with a 65% clean-image false-alert rate. At the
validation-selected 0.30 threshold, precision/recall/Dice were
13.37%/31.89%/18.85%, with an 87.5% clean-image false-alert rate. These
development results are not an independent validation, and this checkpoint
must not be used for forensic conclusions.

The original v3 checkpoint was evaluated on the MISD benchmark
(Zenodo DOI [10.5281/zenodo.5525829](https://doi.org/10.5281/zenodo.5525829),
CC BY 4.0 as stated in the Zenodo record). Download `Dataset.zip` from the
record, then run:

```powershell
python evaluate_misd.py --archive "C:\datasets\MISD_Dataset.zip" --checkpoint "models\manipulation_unet_imd2020_v3.pth" --device cpu
```

The evaluator verifies the published archive checksum, keeps the checkpoint
threshold fixed, links all component masks, and records archive/model hashes.
Only spliced files with exact mask matches and verified image alignment are
scored; unmatched samples are reported. This benchmark covers synthetic
multiple-splicing and is not sufficient by itself to establish general
forensic reliability. The test data is for research evaluation; retain its
required attribution and respect the dataset record's license.

The current checkpoint's fixed-threshold MISD result is recorded in
`models/manipulation_unet_imd2020_v3.misd-evaluation.json`. At threshold 0.50,
pixel precision was 5.53%, pixel recall 84.82%, pixel Dice 10.39%, and the
authentic-image false-alert rate was 100% (source-cluster bootstrap 95% CI:
100%-100%). On tampered images alone, pixel precision was 22.49% and Dice was
35.56%. Only 235 of 303 spliced images had exact, aligned masks; all 619
authentic images were included. This result is inadequate for forensic use;
the model must not be used to support an authenticity verdict.

### Data and validation protocol for the next model

The next model iteration is scoped to pixel localization of splice edits.
It is a review aid, not an image-authenticity classifier or forensic verdict.

- Treat the existing IMD2020 data as development data only. The internal test
  split has already been reused and must not be described as an independent
  final test.
- The MISD report above is an external result for the v3 checkpoint only.
  MISD is now classified as development data for future checkpoints; never
  present a score from it for a model trained or tuned on MISD as independent
  validation.
- NIST access is currently unavailable. The CSI-IMD subset is an independent
  evaluation for v4 only; because its results are now known, do not use that
  subset as final independent validation for future checkpoints. If NIST
  becomes available, confirm the
  [NIST Nimble Challenge 2017 terms](https://www.nist.gov/itl/iad/mltg/nimble-challenge-2017-evaluation)
  permit the intended use and keep development and evaluation resources
  separate. Otherwise, obtain another authorized independent benchmark or
  collect a prospective expert-reviewed set.
- Require documented provenance and licensing, aligned pixel masks, and
  source/case identifiers. Have annotations independently reviewed and
  disagreements adjudicated. Keep all images from the same source, case, or
  derivative family in one split to prevent leakage.
- Before claiming final validation, have a qualified reviewer define
  acceptable error rates for the intended use. Select checkpoints and
  thresholds on development data only; then freeze both before running the
  held-out evaluation. Report image-level false-alert rate, detection
  sensitivity, localization metrics, subgroup results, and source-cluster
  confidence intervals.

Development training may proceed with IMD2020 and the prepared MISD data,
subject to their terms, but it cannot establish reliability. Do not mark a
checkpoint validated or open the application gate until a fresh, authorized,
independent evaluation set and pre-agreed acceptance criteria are available.

The tests exercise session creation, account isolation, the health check,
multi-image uploads, metadata and hash recording, thumbnail generation, and
rejection of invalid image data. No evaluation claims are made about
comparison, anomaly detection, manipulation classification, or OCR in this milestone.

## Milestones

1. **Working foundation — implemented.** Session management, validated uploads, originals, thumbnails, metadata, and hashes.
2. **Visual comparison — next.** Alignment and pairwise difference/SSIM results, changed regions, matrix, and known-transformation tests.
3. Anomaly baseline.
4. Validated manipulation analysis, only if a suitable model and data are available.
5. OCR and document comparison.
6. Reports and hardening.
