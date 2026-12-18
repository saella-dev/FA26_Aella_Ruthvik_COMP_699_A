# Historical Manuscript Fragment Reconstruction & Evidence Explorer

A Flask-based research prototype for cataloguing digitized historical manuscript fragments, managing their descriptive records, comparing candidate fragments, and recording researcher review decisions.

**Developer:** Sai Ruthvik Reddy Aella  

## Contents

1. [Project purpose](#1-project-purpose)
2. [Objectives](#2-project-objectives)
3. [Features](#3-features)
4. [Research matching method](#4-research-matching-method)
5. [Architecture](#5-architecture)
6. [Database design](#6-database-design)
7. [Technology stack](#7-technology-stack)
8. [Project structure](#8-project-structure)
9. [Installation](#9-installation)
10. [Running the application](#10-running-the-application)
11. [Using the application](#11-using-the-application)
12. [Routes](#12-routes)
13. [Testing](#13-testing)
14. [Configuration](#14-configuration)
15. [Security, privacy, and operational notes](#15-security-privacy-and-operational-notes)
16. [Limitations](#16-limitations)
17. [Future development](#17-future-development)
18. [Project status](#18-project-status)

## 1. Project purpose

Historical manuscripts are often damaged, incomplete, dispersed, or preserved as separate fragments in different collections. Researchers may need to inspect many catalogue records and images to identify fragments that deserve closer comparison. This project provides one local workspace for recording fragment metadata, preserving image files, searching the catalogue, comparing candidate records, and documenting review decisions.

The system is designed as a research-support application. It does not automatically reconstruct a manuscript or certify historical relationships. It helps organize evidence and prioritize candidates for human examination.

## 2. Project objectives

- Maintain a structured catalogue of manuscript fragment records.
- Store identifiers, titles, collection details, references, descriptions, transcriptions, and images.
- Support search, filtering, sorting, and paginated browsing.
- Compare a selected fragment with other registered fragments.
- Produce explainable visual, text and metadata similarity scores.
- Validate and rank page sequences, manually compose images, and evaluate known candidate pairs.
- Store ranked candidate results and researcher decisions.
- Export catalogue records and comparison results to CSV.
- Provide a maintainable Flask application structure and automated tests.

## 3. Features

### 3.1 Collection dashboard

The dashboard provides catalogue totals, category counts, comparison totals, and review-status counts. Records are displayed as cards with an image preview, identifier, title, collection, page reference, and quick links.

### 3.2 Fragment registration and metadata

A record can contain:

- Manuscript or fragment title (required)
- Unique fragment identifier (required)
- Category: `orphan`, `paired`, or `complete`
- Collection or archive name
- Page or folio number
- Manuscript reference or shelfmark
- Physical or historical description
- Transcription text
- Image file (required for a new record)

The identifier is unique in the database. The application validates required fields, category values, file extensions, and whether the uploaded content can be read as an image.

### 3.3 Record maintenance

Users can open a record, edit its metadata, optionally replace its image, or delete the record. Deleting a fragment also deletes its related comparison rows through SQLite foreign-key cascading. The corresponding image file is removed by the application.

### 3.4 Search, filters, sorting, and pagination

The collection supports keyword search across title, identifier, page number, collection, manuscript reference, description, and transcription. Users can filter by category and collection, sort by newest, oldest, title, or identifier, and move through pages of results. The default page size is configured in `config.py`.

### 3.5 Candidate comparison

A user can run a comparison from a fragment detail page. The application compares the source with the other records that have readable image files, ranks the candidates, and stores up to the configured maximum number of results. The detail page displays visual, text, and combined scores when available.

### 3.6 Researcher review workflow

Each saved candidate has a review status:

- `pending` — not yet reviewed
- `accepted` — accepted as a candidate by the application's reviewer
- `rejected` — rejected by the reviewer

A reviewer can add notes. An accepted status is a recorded application decision; it is not independent scholarly authentication.

### 3.7 CSV reports

- **Catalogue export:** `/export.csv` exports fragment metadata.
- **Comparison export:** `/export/matches.csv` exports source/candidate identifiers, scores, review status, notes, and creation date.

CSV text values are prefixed when they begin with spreadsheet formula characters to reduce formula-injection risk when files are opened in spreadsheet software.

### 3.8 Reconstruction, ordering and evaluation

- Relationships: directed edge table, numeric page-order validation, optional exact-match and position accuracy, and up to ten ranked alternatives for 2–7 distinct record IDs. Every adjacent edge must have a positive saved score and must not be rejected.
- Reconstruction: server-generated PNG preview, manual X/Y offsets and rotation, notes, saved PNG download. Images are reduced to at most 900 pixels per side. No automatic physical alignment is claimed.
- Evaluation: register known directional pairs and compute Top-1, Top-3 and Top-5 hit rates per labelled source. Missing rankings count as misses; no labels means no metric.

### 3.9 Health check

`/health` performs a simple database connectivity check and returns JSON status. It is intended for local diagnostics, not a complete production monitoring service.

## 4. Research matching method

The matching module is a transparent baseline, not a trained machine-learning model.

### 4.1 Image descriptor

1. Open and validate the image with Pillow.
2. Correct EXIF orientation where available.
3. Convert the image to grayscale.
4. Resize/fit it to a fixed 64 × 64 comparison size after limiting its working dimensions.
5. Apply Pillow's edge filter.
6. Center and normalize the resulting pixel descriptor.
7. Compare two descriptors using cosine similarity.

The cosine calculation is converted to a 0–100 display score. This descriptor is intentionally simple and may respond to image content, layout, contrast, cropping, and image quality. It is not a fragment-joining algorithm.

### 4.2 Text similarity

When both records contain transcription text, whitespace is normalized and case is ignored. Python's `difflib.SequenceMatcher` calculates a character-sequence similarity ratio. If either transcription is empty, the text score is recorded as unavailable rather than as zero.

### 4.3 Metadata and combined score

Metadata evidence averages available exact case-insensitive comparisons of title, collection and manuscript reference, plus numeric page proximity (100 / (1 + absolute page difference)). Shared transcription keywords are also displayed.

Default weights: visual 60, text 30, metadata 10. Each weight must be between 0 and 100, with at least one positive weight. The combined score is the sum of available score × weight divided by the sum of their positive weights. Missing evidence is excluded, not treated as zero. For example, visual 40 and metadata 80 with no text gives (40 × 60 + 80 × 10) / 70 = 45.71. These weights are not historically calibrated.

### 4.4 Interpretation

A higher score means the records are more similar according to this particular baseline. It does not measure historical authenticity, provenance, material compatibility, handwriting identity, or physical edge fit. Review results with original images and reliable archival metadata.

## 5. Architecture

The application uses a small layered architecture:

```text
Researcher / Browser
        |
        v
HTML templates + CSS
        |
        v
Flask routes (src/app/fragments.py)
        |
        +----------------------+--------------------+
        |                      |                    |
        v                      v                    v
Fragment/catalogue logic  Matching module       CSV reports
        |                 (matching.py)         (catalogue/matches)
        |                      |
        +-----------+----------+
                    |
                    v
             SQLite database
                    |
                    v
          Local image upload folder
```

- **Presentation:** Jinja templates and CSS.
- **Application:** Flask routes, validation, and request handling.
- **Matching:** Pillow image processing, cosine similarity, and `difflib` text comparison.
- **Persistence:** SQLite tables and local image files.

## 6. Database design

### `manuscript_fragments`

Stores the catalogue record. Important fields include `id`, `title`, `fragment_identifier`, `fragment_type`, `collection_name`, `page_number`, `manuscript_reference`, `description`, `transcription`, `image_filename`, `created_at`, and `updated_at`.

### `fragment_matches`

Stores a directed comparison from a source fragment to a candidate fragment. Important fields include `source_fragment_id`, `candidate_fragment_id`, `score`, `visual_score`, `text_score`, `method`, `review_status`, `review_notes`, and `created_at`.

A unique constraint prevents duplicate source/candidate rows. Foreign keys connect comparison rows to fragment records and cascade when a fragment is deleted. Indexes support common category, collection, identifier, date, and source-score lookups.

The `reconstructions` table stores source/candidate IDs, offsets, rotation, notes and PNG data. The `known_pairs` table stores directional evaluation labels. Match rows also store metadata scores, page scores and shared keywords.

The database initializer includes additive migrations for the fields introduced by earlier versions. Back up the database before upgrading an existing research installation.

## 7. Technology stack

| Technology | Use |
|---|---|
| Python | Application and research logic |
| Flask | Web framework and routing |
| SQLite | Relational storage |
| HTML5 / Jinja | Page structure and templates |
| CSS3 | Responsive user interface |
| Pillow | Image validation and preprocessing |
| Python `difflib` | Preliminary text comparison |
| pytest | Automated testing |
| Git / GitHub | Version control |
| Visual Studio Code | Development environment |

## 8. Project structure

```text
historical_manuscript_reconstruction/
├── run.py
├── config.py
├── requirements.txt
├── README.md
├── CHANGELOG.md
├── PROJECT_STRUCTURE.txt
├── seed_demo.py
├── .gitignore
├── src/
│   └── app/
│       ├── __init__.py
│       ├── database.py
│       ├── fragments.py
│       ├── matching.py
│       ├── ordering.py
│       ├── sequences.py
│       ├── reconstruction.py
│       ├── evaluation.py
│       ├── templates/
│       │   ├── base.html
│       │   └── fragments/
│       │       ├── index.html
│       │       ├── new.html
│       │       ├── detail.html
│       │       ├── delete.html
│       │       ├── ordering.html
│       │       ├── evaluation.html
│       │       └── reconstruction.html
│       └── static/
│           └── css/style.css
├── tests/
│   ├── conftest.py
│   ├── test_fragments.py
│   ├── test_integration_features.py
│   ├── test_evaluation.py
│   ├── test_reconstruction.py
│   ├── test_sequences.py
│   └── test_server_workflow.py
├── docs/
│   ├── step_2/week_3/
│   └── step_3/
│       └── UPDATE_NOTES.md
└── instance/                 # created locally; not committed
    ├── manuscripts.sqlite3
    └── uploads/
```

`instance/` is generated at runtime and contains local database and upload data. It is excluded from version control by `.gitignore`.

## 9. Installation (Windows 10/11)

### 9.1 Prerequisites

Install [Python](https://www.python.org/downloads/) (3.13 recommended for reproducing the development environment), [VS Code](https://code.visualstudio.com/), and optionally [Git](https://git-scm.com/downloads). Select Add Python to PATH in the Python installer. Install the Python extension in VS Code. Restart the terminal after installing Python.

### 9.2 Obtain the project (choose one method)

**ZIP:** Download the final project ZIP. In File Explorer choose Extract All. Open the extracted folder containing `run.py` and `requirements.txt`, not the `src` folder. Example PowerShell extraction (adjust the ZIP location if needed):

```powershell
Expand-Archive -LiteralPath "$HOME\Downloads\manuscript_final_requirements.zip" -DestinationPath C:\
cd C:\historical_manuscript_reconstruction
code .
```

If `code` is unavailable, open VS Code and choose File > Open Folder. Do not extract over an existing project containing research data.

**Git:** Alternatively, if you have repository access:

```powershell
git clone https://github.com/saella-dev/FA26_Aella_Ruthvik_COMP_699_A.git historical_manuscript_reconstruction
cd historical_manuscript_reconstruction
code .
```

The Git branch may differ from the submitted ZIP; verify the version before reporting results.

### 9.3 First-time setup

In VS Code choose Terminal > New Terminal (PowerShell). Run each command in order:

```powershell
cd C:\historical_manuscript_reconstruction
Get-Location
Get-ChildItem run.py, requirements.txt
python --version
python -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip check
python -c "import sys, flask, PIL; print(sys.executable); print('Dependencies available')"
```

Use your actual project path if different. Create the virtual environment only on first setup; do not copy a virtual environment from another computer. If Python is not recognized, try `py -3.13 -m venv .venv` after installing Python. Select `.venv\Scripts\python.exe` using VS Code's Python: Select Interpreter command. The prompt should show `(.venv)` after activation.

## 10. Running the application

### First launch and every subsequent session

```powershell
cd C:\historical_manuscript_reconstruction
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
python run.py
```

Open http://127.0.0.1:5000/ in a browser. Keep the terminal open. Press Ctrl+C to stop. The database and upload directory are created automatically. Debug mode is off by default. Do not expose the development server publicly.

### Run without activating PowerShell scripts

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

### Troubleshooting

| Problem | Resolution |
|---|---|
| No module named flask | Activate the correct environment and run `python -m pip install -r requirements.txt`. |
| Cannot open run.py / requirements.txt missing | Return to project root. Use `Get-ChildItem -Recurse -Filter run.py` to locate it. |
| Script execution disabled | Use process-only execution policy above, or the direct interpreter command. |
| Existing environment inside src | Use `.\src\.venv\Scripts\Activate.ps1` from the root if that environment exists; keep run.py in the root. |
| Port 5000 already in use | Stop the previous server, or run `python -m flask --app run run --port 5001` and open http://127.0.0.1:5001/. |
| Browser cannot connect | Check terminal errors and use the address printed by Flask. |
| Missing image | Edit the record and upload its original image again. |

Health check: open http://127.0.0.1:5000/health or run `Invoke-RestMethod http://127.0.0.1:5000/health` in another terminal.

## 11. Using the application and manual website testing

### 11.1 Prepare a fresh dataset

Use four distinct historical manuscript page images from a permitted archive, and two cropped halves of one of those pages. Record the original archive URL, shelfmark and folio labels. Cropped halves are simulated fragments, not independently discovered artefacts. Use JPG or PNG for reliable browser previews. The supported upload extensions also include JPEG, TIFF and WebP; maximum request size is 10 MB.

Example controlled test records (replace example identifiers and numeric page labels with verified source information):

| Identifier | Numeric page | Category |
|---|---:|---|
| TEST-01 | 1 | complete |
| TEST-02 | 2 | complete |
| TEST-03 | 3 | complete |
| TEST-04 | 4 | complete |
| TEST-02-L | 2 | orphan |
| TEST-02-R | 2 | orphan |

Use consistent title, collection and manuscript reference for pages from the same manuscript. Leave transcription blank if unavailable. Do not invent historical metadata. For a clean test, use a separately extracted project folder with its own instance directory; preserve existing research data.

### 11.2 Manual test workflow

| Step | Website action | Expected result |
|---|---|---|
| 1 | Open dashboard; New fragment; enter title, unique identifier, category, collection, page, reference, description, transcription if known; upload image and save. Repeat for six records. | Six records in an otherwise empty database. |
| 2 | Search TEST-02-L, filter orphan, sort, edit description. | Correct record and saved changes. |
| 3 | Try duplicate identifier, missing title, unsupported file or invalid image. | Validation rejects invalid input. |
| 4 | Open each record and run comparison with 60/30/10 weights. | Five candidates per record and 30 directed matches if all six images are readable and no other records exist. |
| 5 | Inspect visual, text, metadata, page evidence and shared keywords; change weights and rerun. | Scores reflect available evidence; missing text is unavailable. |
| 6 | Review a candidate, enter notes, save accepted or rejected status, rerun matching. | Review persists for retained candidates. One accepted and one rejected gives 28 pending in the clean six-record test. |
| 7 | Open Relationships. | Directed edge table with scores and statuses. |
| 8 | Validate correct and incorrect page sequences (see below). | Valid/invalid and optional reference accuracy. |
| 9 | Generate ranked sequences for the four complete pages. | Valid alternatives with mean adjacent scores, or an insufficient-evidence message. |
| 10 | Open left fragment, choose right fragment candidate, click Reconstruct. | Manual PNG preview and download work. |
| 11 | Open Evaluation, add known directional pairs and inspect Top-K. | Hit rates reflect saved rankings and labels. |
| 12 | Export catalogue and matches CSV; open downloaded files. | Correct metadata, scores and review details. |
| 13 | Restart application and revisit records. | Saved data remains available. |

### 11.3 Ordering test

Check actual IDs on Relationships. If complete pages 1–4 were inserted first into an empty database, IDs may be 1,2,3,4. Enter proposed `1,2,3,4` and known `1,2,3,4`; click Validate and evaluate. Expect valid, exact match Yes, 100% position accuracy. Then enter proposed `4,3,2,1` with the same known order; expect invalid, exact match No, 0% accuracy, provided numeric pages and shared reference/collection are recorded as above. Generate ranked sequences using `1,2,3,4` after running matching for each source. Scores depend on the actual images and review decisions. Equal page numbers are allowed; ordering does not establish physical joins.

### 11.4 Reconstruction test

Select Reconstruct for the left-to-right candidate. Start with X=400, Y=0, rotation=0; click Generate preview. Adjust X to the displayed width of the resized left fragment for side-by-side alignment, and adjust Y/rotation as needed. Enter notes identifying the controlled crop test. Click Save and download PNG. Open the downloaded image and verify the alignment. Offsets are limited to ±1800 and rotation to ±180 degrees. PNG and notes are saved in SQLite.

### 11.5 Evaluation test

Register TEST-02-L → TEST-02-R and TEST-02-R → TEST-02-L as known pairs for the controlled crop test. Run matching for both sources. Top-K measures whether any known candidate appears in the first K saved results. With six readable records and all five candidates saved per source, Top-5 should be 100% for these two labels. Top-1 and Top-3 depend on actual rankings; no fixed historical accuracy is promised. Do not label unrelated pages merely to obtain a desired score.

### 11.6 Optional synthetic demo

```powershell
python seed_demo.py
```

This creates synthetic sample records, not historical artefacts. Do not mix them into a controlled historical test unless intended.

## 12. Routes

| Route | Method | Purpose |
|---|---|---|
| `/` | GET | Dashboard, search, filters, sorting, pagination |
| `/fragments/new` | GET, POST | Create a fragment record |
| `/fragments/<id>` | GET | View a fragment and its candidate matches |
| `/fragments/<id>/edit` | GET, POST | Edit metadata or replace image |
| `/fragments/<id>/delete` | POST | Delete a record and related comparisons |
| `/fragments/<id>/match` | POST | Run candidate comparison |
| `/matches/<id>/review` | POST | Save a review status and notes |
| `/uploads/<filename>` | GET | Serve a stored image |
| `/export.csv` | GET | Download catalogue CSV |
| `/export/matches.csv` | GET | Download comparison CSV |
| `/health` | GET | Check application/database availability |
| `/fragments/<id>/delete` | GET | Confirm deletion |
| `/ordering` | GET, POST | Validate and rank sequences |
| `/evaluation` | GET, POST | Register known pairs and view Top-K |
| `/reconstruct/<source>/<candidate>` | GET, POST | Preview and save composite |
| `/reconstructions/<record_id>` | GET | Download saved PNG |

## 13. Testing

Install the requirements, activate the virtual environment, and run:

```powershell
python -m pytest -v
# Or concise output:
python -m pytest -q
```

The test suite covers application startup, dashboard rendering, registration, required-field checks, upload validation, duplicate identifiers, record details, search, editing, category/collection filtering, candidate matching, review updates, CSV exports, and the health endpoint.

Do not report that tests pass unless this command has been run against the exact code version being submitted. For manual testing, create a record, open it, edit it, run matching against at least one other record, update a review, export both CSV reports, and verify the downloaded contents.

The suite also includes reconstruction, sequence ranking, evaluation and server-rendered workflow tests. Capture actual output and screenshots of dashboard, matching, review, ordering, reconstruction, evaluation and exports. Do not reuse old scores as new test results.

## 14. Configuration

Settings are defined in `config.py`:

- `SECRET_KEY`: Flask session/signing key. Set a strong environment variable for deployment.
- `MAX_CONTENT_LENGTH`: maximum request size (10 MB by default).
- `ALLOWED_EXTENSIONS`: allowed image extensions.
- `PAGE_SIZE`: number of records shown per dashboard page (12 by default).
- `MAX_MATCH_CANDIDATES`: maximum ranked candidates saved per comparison (10 by default).

The default secret is for local development only. Set `SECRET_KEY` in the environment before any shared deployment. The database and upload folder are configured through the Flask application configuration; by default they are created under the Flask `instance/` directory.

### Backup and restore (Windows)

Stop Flask before copying data. From the project root:

```powershell
$backup = Join-Path $HOME ("manuscript-backup-" + (Get-Date -Format "yyyyMMdd-HHmmss"))
Copy-Item -LiteralPath .\instance -Destination $backup -Recurse
```

Keep the backup private. Restore by copying the backed-up instance folder into a separate stopped project installation, or after preserving the current instance. Do not overwrite existing data without a verified backup.

## 15. Security, privacy, and operational notes

- Uploaded files are restricted by extension, checked as readable images, assigned generated filenames, and limited by request size.
- SQL queries use parameter placeholders for user-supplied values.
- CSV export protects cells beginning with common spreadsheet formula characters.
- The application has no user authentication or role-based authorization in this release. Anyone who can access the running application can use its routes.
- CSRF protection, production-grade authorization, HTTPS termination, rate limiting, audit logging, malware scanning, and managed backups are not implemented in this prototype.
- Keep the application on a trusted local network until those controls are added.
- Back up both the SQLite database and the `instance/uploads/` directory together. A database-only backup does not preserve the uploaded images.
- Do not commit private manuscript images, personal data, `.env` files, database files, or the virtual environment to a public repository unless you have permission and a clear data policy.

## 16. Limitations

- The image descriptor is a simple edge-based baseline, not a learned visual embedding.
- The text comparison is character-sequence matching, not OCR, translation, semantic analysis, or historical-language processing.
- There is no automated handwriting recognition or automatic fragment-edge alignment.
- The weights have not been calibrated on an expert-labelled manuscript dataset.
- Similarity scores can be affected by scan quality, cropping, orientation, scale, background, and layout.
- There is no expert-verified ground-truth evaluation dataset bundled with the application.
- There is no authentication, multi-user collaboration, or role-based access control.
- The application is a development/research prototype, not a production archival repository.

## 17. Future development

Potential next stages include secure authentication and roles, CSRF protection, audit history, archival metadata standards, image alignment and feature matching, OCR for suitable scripts, language-aware text comparison, expert-labelled evaluation data, expanded precision/recall and Top-K evaluation, visual comparison overlays, advanced automatic alignment beyond the existing manual reconstruction workspace, database migration to PostgreSQL, and deployment with a production WSGI server and HTTPS.

Any advanced matching model should be selected and evaluated using an appropriate dataset. The project should not claim a model is implemented until its code, training/evaluation data, and measured results are included.

## 18. Project status

This release expands the earlier Flask/SQLite prototype with a more complete research workflow: dashboard summaries, richer search, collection/category filters, sorting, pagination, improved record editing, image replacement, comparison review notes, separate catalogue and match exports, a health endpoint, and responsive page layouts.

The core scope remains a local research prototype. Review the actual automated test output and perform the manual workflow checks before treating a build as a submission-ready release.

---

**Project:** Historical Manuscript Fragment Reconstruction & Evidence Explorer  
**Backend:** Python / Flask  
**Database:** SQLite  
**Frontend:** HTML / Jinja / CSS  
**Image processing:** Pillow  
**Testing:** pytest  
**Status:** Enhanced academic research prototype


## Documentation verification

This README describes the source in `manuscript_final_requirements.zip`. The source was inspected for routes, configuration, matching, ordering, reconstruction and evaluation. A fresh automated test run in the documentation environment was blocked because Flask was not installed. Run the supplied test commands on your configured laptop before claiming a pass. No application source files were changed.
