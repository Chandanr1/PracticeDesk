# Practice Desk

Accountants can upload a client's invoices, scans and agreements, compare printed totals with the rows, and ask questions that link back to the original page. Each practice controls who can open each client. Previously published documents remain searchable while a worker processes the next batch.

**Try it locally** · Follow the [Windows quickstart](#native-windows-quickstart), then [sign up](http://127.0.0.1:8000/signup/) for an empty practice or [seed two practices](#try-the-two-practices) for the [five-minute walkthrough](DEMO.md). The [Render Free and Supabase configuration](DEPLOY.md) awaits live HTTPS verification. For a hosted review, use only the temporary accounts supplied privately with the submission. A fresh signup has no access to the demo firms.

[System design and sizing](HLD/README.md) · [API, data model and sequence](LLD/README.md) · [Repeatable evaluation](EVALUATION.md) · [Requirement coverage](REQUIREMENTS.md)

## Native Windows quickstart

Use 64-bit CPython 3.13, PowerShell, internet access for setup and a writable local checkout with ports 8000 and 55432 free. Run commands from the repository root. The launcher installs portable PostgreSQL 17.12 and the OCR assets. No system PostgreSQL, Docker, GPU or API key is needed.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: --require-hashes -r app\requirements.lock
.\.venv\Scripts\python.exe scripts\windows.py setup
.\.venv\Scripts\python.exe scripts\windows.py start
```

Leave that terminal running. On later starts use only the last command. The launcher applies migrations, starts a local PostgreSQL cluster on `127.0.0.1:55432` and runs Waitress and the Django worker as separate processes. Port 8000 must be free. Keep the database directory on local disk and avoid synchronizing a running PostgreSQL cluster between devices.

1. [Create a practice](http://127.0.0.1:8000/signup/) with a new username. Usernames use 3–40 letters, digits, dots, hyphens or underscores and are case-insensitive. Practice names are display labels. Identical names never join firms.
2. Choose **Manage clients**, enter a name and click **Create client**. You are assigned automatically. Use **Open workspace** and return to **Practice overview**. Signup always creates a solo practice. Additional members for the comparison demo come from the setup below.
3. Choose **Run system check**. Close the browser, [sign in](http://127.0.0.1:8000/login/) again and open the [workspace](http://127.0.0.1:8000/workspace/). Confirm **Completed**, both timestamps and the verified file message.
4. [Health](http://127.0.0.1:8000/healthz/) returns only the web/database status. A completed check additionally proves worker, PDF, OCR and shared storage access.

### Configuration and verification

[Example settings](.env.example) show dummy values. Let [setup](scripts/windows.py) generate a new ignored `.env`. It never overwrites an existing one. Set `PUBLIC_HOST` to an empty value for loopback. Keep `DJANGO_SECRET_KEY`, `DB_PASSWORD` and the bootstrap-only `PG_ADMIN_PASSWORD` distinct and secret. If `DJANGO_SECRET_KEY` is set in the process environment, Django expects the other settings there too. See [settings](app/config/settings.py) for defaults.

With the launcher running, open a second PowerShell at the root. The first command is safe to repeat after startup. The launcher already runs `python manage.py worker` from `app/`. For a separate worker on this local database use `.\.venv\Scripts\python.exe app\manage.py worker`.

```powershell
.\.venv\Scripts\python.exe app\manage.py migrate --noinput
.\.venv\Scripts\python.exe app\verify.py
```

The verifier discovers all tests under `app/` using a separate PostgreSQL test database. Coverage includes account isolation, uploads, competing claims, an abrupt worker exit, OCR subprocesses, index visibility, retries, integrity and access control. Run only the queue checks with `.\.venv\Scripts\python.exe app\manage.py test desk.test_jobs --noinput -v 1`.

To verify restart persistence, note the check ID, run `.\.venv\Scripts\python.exe scripts\windows.py stop`, wait for shutdown and run the start command again. Sign in and compare the ID, timestamps and checksum status. Keep `data/pgdata`, `storage/` and `.env` across restarts.

### Database log privacy

The Windows launcher and Compose set PostgreSQL's `log_error_verbosity=terse` and `log_min_error_statement=panic` to keep rejected values and failing statements out of ordinary error logs. Restart an existing stack to apply these settings. With the native stack running, run `.\.venv\Scripts\python.exe scripts\check_windows_logs.py`. It triggers a duplicate in a temporary table and checks that the database recorded the constraint without the synthetic value. On a separate database host configure equivalent safeguards, disable statement and parameter logging and verify the actual logs before accepting uploads. Keep existing logs private.

### Supplied fixtures

Optional, for someone who has the approved ZIP or its extracted directory. Keep it outside the checkout. This [runner](evaluation/fixtures.py) uses a disposable local database, private temporary files and worker processes. It does not populate the demo. Open its report under `artifacts/evaluation/` and compare with the [measured cases](EVALUATION.md#observations-from-the-supplied-zip).

```powershell
$source = Read-Host 'Path to the fixture ZIP or folder'
.\.venv\Scripts\python.exe evaluation\fixtures.py $source
```

## Upload and search

1. Open an assigned client. The header shows your practice and role. Use the client name to switch workspaces. Select **Upload files**, drop a batch or use the keyboard file picker, then confirm. The receipt covers acceptance only. **Documents** updates while work is pending. Use **Details** for timestamps and **Job history** for attempts and failures.
2. Open a Ready filename as staff. Compare **Printed**, **Computed** and **Difference** in **Overview**. Check **Rows**, ordered **Text**, **Review** and **Open JSON**. Select a field, row or warning to highlight its source. Wide tables scroll inside their own frame. The page and highlight rotate together. Use **Return to selection** on a narrow screen and **← Documents** to return to your filtered list.
3. While a longer document processes, repeat a search against a Ready file. Try a renamed copy, changed bytes under the same name and a damaged PDF alongside a valid file. Identical bytes in the same workspace reuse the original document and job, including failures. New bytes get a new ID.

| Bound | Local behavior |
| --- | --- |
| File and batch | Up to 50 files and 100 MiB of file data per batch, 20 MiB per file. PDF, PNG and JPEG signatures. Empty, oversized or unknown files get individual errors. Multipart requests above 102 MiB including overhead or more than 100 file parts can be refused as a whole. Set a matching body cap at the reverse proxy. |
| Workspace | 50 distinct PDFs plus 50 distinct images. Pending work counts. Terminal failures release their slot. Digest checks precede quota checks. |
| Decode | 100 pages per PDF, single-frame images, 25 million pixels and 20,000 pixels per side. See [extraction limits](#local-extraction). Structural damage may be reported by the worker after acceptance. |
| Time | 45 seconds without a new page preview, 300 seconds for extraction and 60 seconds for staging checked at batch boundaries. The worker sets a 30-second PostgreSQL statement limit. A 90-second lease protects publication. |
| Recovery | Up to three claims total. Transient failures become eligible after 10 then 60 seconds. **Retry now** advances a scheduled retry within the same budget. Permanent, exhausted and access failures cannot be retried from the UI. Check permissions, storage or configuration, and use corrected source files for invalid input. |

PostgreSQL retains jobs, history, validated page and table data, chunks and the active revision. Private storage retains hashed originals and rendered pages. Preserve both together across restarts. The worker reclaims expired attempts and rebuilds from the original. A failed generation never becomes searchable. After an interruption, run `.\.venv\Scripts\python.exe app\manage.py clean_uploads` to remove unreferenced generated files older than one hour. The command checks current database references under a client lock. It leaves failed jobs' referenced originals intact. See [queue details](LLD/README.md#claims-publication-and-restart).

## Ask your documents

Use **Ask documents** for a question. For a keyword lookup, staff can use **Find text** to return up to 30 matching passages from the Ready index. Select a citation or matching filename to open its evidence. Use **Close** or Escape to return. A client switch clears local drafts and cancels in-flight requests. Work already accepted on the server can finish for the original client. If a request times out, check the list or history before retrying.

Choose **All Ready documents** or a single Ready file, then ask a question such as “Who supplied the timber?” or “What is the deadline for late refrigerated cargo?” Use the document link to inspect its source. **More evidence** opens additional supporting passages. The restricted client role can ask across Ready files, select its own Ready uploads and open cited crops only. **My history** lists the latest 20 questions for the current assignment. Saved answers show their original index version. Each question is independent. Include the item or condition each time.

The answer shows the ranking cache result, total server time, pending count and workspace version. Repeat a question for a warm **HIT**. Change the file filter for a **MISS**. A new publication changes the version. Repeated answers always require live access checks. The process-local cache holds at most 256 ordered ID lists for 120 seconds each. Different web processes can each incur a cold miss.

[Retrieval](LLD/README.md#search-correctness-and-reuse) uses a local PostgreSQL text index, language normalization, lexical reranking and extractive claim rules. No external service, GPU or embedding model is required. Missing support produces “Not found in the indexed documents”. The vocabulary is English and bounded. Unusual paraphrases, relationships expressed only by an alias and complex legal amendments can require manual review. Always check the cited document. Run `.\.venv\Scripts\python.exe app\manage.py test desk.test_chat --noinput -v 1` for isolated chat regressions.

## Local extraction

For a private offline report on approved files, run these commands after native setup.

```powershell
$folder = Read-Host 'Path to approved samples'
.\.venv\Scripts\python.exe app\manage.py extract_local $folder
```

Open the new `artifacts/extraction/run-…/index.html` locally. Choose a field, row, heading, flag or transcription line to highlight it on the original page. **All boxes** shows an annotated PNG. **Validated JSON** opens the complete structured result. The manifest records SHA-256, duration and status by file. A run with a deliberately damaged file can use `--expect-rejections 1`. Inspect which file failed and why. A count alone cannot establish correctness.

Keep this report private. It contains document text, names and page images. The command refuses a configured public host and runs independently of the web app and worker. Run only on local files you have permission to read. No originals or reports belong in a static directory, build or public repository.

- **Clean PDFs.** PDFium reads glyph positions. The extractor groups words by baseline and spacing, separates adjacent columns and links rows to headings. It retains repeated tax lines, source signs and page breaks. Currency calculations use decimal strings and a 0.01 absolute tolerance. [See the JSON contract](LLD/README.md#local-extraction-contract).
- **Scans and handwriting.** Weak native text triggers page OCR. Larger embedded images get a separate crop on otherwise digital pages. Tesseract estimates orientation. NumPy and Pillow isolate printed and coloured strokes. The [English PP-OCRv5 mobile recognizer](https://huggingface.co/PaddlePaddle/en_PP-OCRv5_mobile_rec_onnx/tree/3fafbc3b5dcf93dd72add9f48368be8a3a2cd33b) runs through ONNX Runtime on CPU. Difficult regions get bounded alternative crops and print may get a Tesseract retry. Models are checksum-verified at setup. No document inference leaves the machine.
- **Limits.** PDF, single-frame PNG or JPEG, 20 MiB each, up to 100 PDF pages, 25 million pixels and 20,000 pixels per side per decoded image. PDF rendering caps the longer edge at 3,200 pixels. At most 100,000 native characters per page, 12 large embedded regions on a mixed page and 600 OCR regions per recognition pass. The CLI scans known extensions in folders and checks file signatures and decoding. Unsupported, damaged or over-limit files receive error codes. Missing OCR assets require running setup again. The standalone evaluation runs synchronously. The web pipeline uses the worker limits above.
- **Review.** A valid schema can still contain recognition errors. Check overlapping notes, punctuation, low-contrast print and ambiguous separators on the original. Cursive black ink, complex spanning cells and unfamiliar labels can defeat segmentation. Sparse copies without a final total stay incomplete. The [local results](EVALUATION.md#observations-from-the-supplied-zip) cover selected fields and rows. Private testing also used ReportLab for new layouts, pdfplumber for independent row checks and Playwright with Chrome for offline highlights.

## Try the two practices

With the native stack running, use PowerShell from the repository root. The first command seeds nine users, memberships and client grants. It leaves the document lists empty on a fresh install. Add approved samples through Upload files. The second opens a private local Windows dialog for the selected account. Close it after signing in. The selector is a role label, not a login.

```powershell
.\scripts\demo.ps1
.\scripts\demo.ps1 -Account both
```

| Practice | Local selector | Access |
| --- | --- | --- |
| Firm A | `owner_a`, `admin_a` | Manage members' access and open both assigned clients |
| Firm A | `both` | Accountant for Juniper Transit and Meridian Venue Works |
| Firm A | `juniper`, `meridian` | Separate accountants, one client each |
| Firm A | `unassigned` | Dev Singh, an accountant without a workspace |
| Firm A | `client` | Restricted client user for Juniper Transit |
| Firm B | `owner_b`, `cedar` | Owner and accountant for Cedar Fulfilment |

Open Juniper and Meridian in separate tabs as `both`. Copy the Juniper link into a separate browser profile signed in as `unassigned`. Expect 404. As `admin_a` go to **Manage clients → Juniper Transit** and assign Dev Singh. Reload the exact link in the other profile and expect 200. Remove the assignment and reload to confirm 404. Repeat with `cedar` to check the other firm stays denied. Two tabs in one browser profile share a login. Use different profiles for different users.

The helper generates unique random logins and encrypts them with Windows DPAPI for the current Windows user in ignored `data/demo.dpapi`. Preserve that file locally. Never upload it, print credentials, pass secrets in arguments or place them in source. Rerunning setup preserves existing assignments and revocations. It refuses mismatched identities. The public signup form cannot join a practice.

On another host, an operator can pipe a fresh secret manager payload directly into `python app/manage.py setup_demo` from the repository root (inside the image use `python manage.py setup_demo`). Supply one JSON object keyed by all nine selectors above, each containing `username` and `password`. Use unique randomly generated lowercase alphanumeric usernames of 3–40 characters and distinct high-entropy passwords of 24–128 characters. Keep credentials in the host's secret store. Share temporary reviewer access only through the private submission form. See the [permission matrix](LLD/README.md#permissions).

## Optional Docker Compose setup

**Runtime verification pending.** The Compose file passed a configuration check only. On a machine with Linux containers and Docker Compose v2 or later, use these commands from the repository root. Use `python3` for the first command on Linux. This builds **one image** for migration, web and worker.

```powershell
python scripts/configure.py
docker compose config --quiet
docker compose build --no-cache migrate
docker compose up -d
docker compose ps
docker compose run --rm web python verify.py
```

The Windows launcher and Compose use separate databases. Stop one before running the other. Named volumes `db-data` and `private-files` persist through `docker compose down` and `docker compose up -d`. Removing volumes destroys this state. Use only `app/` as the build context. The web service binds to host loopback, PostgreSQL has no published port and the worker has no HTTP listener. The image runs as a non-root user. It loads native PDFium and Tesseract from hash-locked wheels.

Use the same browser checks at [localhost](http://127.0.0.1:8000/signup/) after startup. Repeat after `docker compose down` and `docker compose up -d` to check both volumes. Run `verify.py` only on a disposable or local stack with a role permitted to create a test database.

## Private staging and production

See [the Render deployment guide](DEPLOY.md) for the single-service Free configuration, sleeping worker and private Supabase storage. For an always-on alternative, use an approved machine at ₹0 with persistent disk. Either run Compose there or use the native Linux process layout below. Neither route requires an Oracle account. Copy only reviewed tracked source, generate independent server secrets and keep staging private. See the [hosting decision](HLD/README.md#portable-deployment-at-zero-hosting-spend).

### Native Linux option (proposed)

Provision a private PostgreSQL 17 database `practicedesk` owned by the non-superuser role `desk`. Supply `DJANGO_SECRET_KEY` and `DB_PASSWORD` as separate random secrets of at least 32 characters. Set `DB_HOST` and `DB_PORT` for this cluster, typically `127.0.0.1` and `5432`. Use a writable, persistent absolute `PRIVATE_ROOT` outside the checkout and set `TESSDATA` to the absolute path of the model directory created below. Use the same settings and unprivileged account for migrations, web and worker. Export the settings into both processes. The worker heartbeat path is read directly from the process environment.

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install --only-binary=:all: --require-hashes -r app/requirements.lock
.venv/bin/python app/assets.py data/tessdata
.venv/bin/python app/manage.py migrate --noinput
```

Run these as **two separate services** from the repository root, with restart on failure and at boot. Set `OMP_THREAD_LIMIT=1` and give the worker a writable `WORKER_HEARTBEAT` file path for monitoring.

```sh
.venv/bin/gunicorn --chdir app --bind 127.0.0.1:8000 --workers 2 --timeout 45 config.wsgi:application
.venv/bin/python app/manage.py worker
```

### Host checks

1. For private staging leave `PUBLIC_HOST` empty, bind only to loopback and use `ssh -N -L 8001:127.0.0.1:8000 user@host`. At [the forwarded port](http://127.0.0.1:8001/signup/), test signup, logout, login and a system check. Restart the services and confirm the same account, timestamps and private checksum. Check that a new job also completes.
2. For authorized public release, set `PUBLIC_HOST` to the exact HTTPS hostname and restart both services. Put only the web port behind a trusted TLS proxy that preserves the Host header and overwrites `X-Forwarded-Proto`. The Windows development launcher is loopback-only. Keep files and PostgreSQL private.
3. Run `python manage.py check --deploy` from `app/` in the deployed environment. Verify the actual HTTPS URL in a fresh external browser after restart and keep it available through review. A local pass alone cannot satisfy this requirement.

## Implementation and tools

- **Extraction** runs on the worker's CPU. [PDFium](app/desk/extraction/pages.py) via pypdfium2 reads text coordinates and renders source pages. [OCR](app/desk/extraction/ocr.py) uses Tesseract through tesserocr, English tessdata, Pillow, NumPy and PP-OCRv5 through ONNX Runtime. The worker validates table links, evidence locations and arithmetic before publication. See [routing and limits](#local-extraction).
- **Search** uses Django, psycopg and PostgreSQL full-text indexes. A [lexical ranker](app/desk/retrieval.py) prioritizes distinctive words and conditions. [Local rules](app/desk/answers.py) assemble supported claims. The web process checks quotes against the authorized page before returning links. No hosted model, embeddings or external document API is used.
- **Failures** stay visible in [job history](LLD/README.md#claims-publication-and-restart). Invalid files fail independently. A temporary failure gets bounded retries. Reprocessing starts from the immutable original. Publication changes the active revision and workspace version together, so an incomplete index cannot enter ranking.
- **Data handling** · The browser uses same-origin HTML, JavaScript and session-authenticated endpoints. Originals and page PNGs use private disk locally and the private Supabase Storage REST API in hosted mode. PostgreSQL holds accounts, extracted text, job state, questions and evidence references. [Locked packages](app/requirements.lock), [model files](app/assets.py) from GitHub and Hugging Face, and [portable PostgreSQL](scripts/windows.py) from the npm registry are downloaded and hash-checked at setup. Document processing requires no network inference. Use synthetic or authorized redacted material. Keep secrets, files, logs and reports outside public source and static roots.
- **Development** · OpenAI Codex assisted with implementation, testing and documentation. Local checks used PowerShell, Git, Django's test runner, a live HTTP client, Chrome with Playwright, Mermaid, ReportLab and pdfplumber. The last two helped generate and independently check private samples. The shipped [evaluation runner](evaluation/fixtures.py) uses PDFium and separate [expected values](evaluation/expected.py). None of the development assistants or private evaluation inputs is required by the application.

### Verified and incomplete

On Windows, the [evaluation](EVALUATION.md) records 58 automated tests, 101 supplied-packet comparisons and eight browser scenarios. The [clean-install record](REQUIREMENTS.md#phase-09-verification) separates the fresh bootstrap and HTTP checks from that earlier packet run. Docker runtime, Linux deployment, public URL, release checkout and continued external availability remain unverified.

Existing members can be assigned. Email invitations and raw original downloads are absent. Scans with faint or overlapping ink can need review. English lexical rules can miss unfamiliar language, so check the source before relying on a result. The worker retries entire documents. The per-firm limit protects other firms from monopolizing multiple workers, but one slow scan can occupy a single-worker host. The [production capacity plan](HLD/README.md#capacity-plan-for-thousands-of-accountants) is an estimate.
