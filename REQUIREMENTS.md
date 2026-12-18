# Practice Desk · Requirements and proof

**Phase 09** · [Quickstart](README.md) · [Five-minute reviewer script](DEMO.md) · [System design](HLD/README.md) · [API contract](LLD/README.md) · [Repeatable cases](EVALUATION.md). The stable IDs below are the current checklist. Earlier verification sections record their own milestone results.

### Phase 10 local audit

**Render build repair.** The dashboard paired `./app/Dockerfile` with build context `.`. Docker resolved each COPY source from the repository root and could not find the application files. [Render settings](DEPLOY.md) specify context `./app` and [the context rules](app/.dockerignore) preserve the source trees. The [image smoke test](app/image_smoke.py) checks Django templates, native PDF rendering, Tesseract and ONNX before a new image can start. The pinned Linux CPython 3.13 x86-64 wheels passed hash verification. Hosted workflow checks are still required for D01.

The clean native stack passed eight Chrome scenarios using the real worker, including concurrent searches, a new page 3 exception and a replayed citation returning 200, 404 and 404 in three separate sessions. The audit exposed a duplicate client name in PostgreSQL error details. The [Windows regression](scripts/check_windows_logs.py) verified that the corrected configuration logs the constraint without the value. The same configuration is in Compose. Docker execution, host logs, public HTTPS and release metadata remain unverified. Local checks do not close D01, D03 or D12.

### Phase 09 verification

| Check | Result | Reproduction and evidence |
| --- | --- | --- |
| Clean Windows bootstrap, 18 December 2026 | PASS | Exported tracked source to a fresh directory. Followed the [native setup](README.md#native-windows-quickstart) with a new virtual environment, hash-checked dependencies, secrets, OCR assets, PostgreSQL cluster and storage. Four desk migrations applied. A repeat migration and second protected seed changed nothing. |
| Clean regression and optional packet | PASS | `.\.venv\Scripts\python.exe app\verify.py` passed 58/58 in 144.957 s before using private inputs. Then [the ZIP command](README.md#supplied-fixtures) passed 101/101 groups including 113 rows, 173 register lines, 48 header values and 102 citation occurrences. Zero failures or skips in either run. [Evaluation](EVALUATION.md) retains the earlier timing sample. |
| HTTP and data contract | PASS | Two new practices over loopback HTTP. Checked 202 mixed receipt, 200 duplicate, terminal extraction failure, 409 retry, Ready export, page image, keyword result, ranked MISS → HIT, history, invalid chat 400 and four foreign 404s. Compared [JSON examples](LLD/README.md#worked-requests) with real handler output including coordinates and quoted text. |
| Demonstrations | PASS | Rehearsed [M01–M05](DEMO.md) using separate authenticated Django test sessions and the persistent worker, plus the evaluation above. Both firms queried during OCR. The Juniper question moved from v2 to v3, then HIT. A renamed duplicate retained the job and version. Workspace and citation links each returned 404 for unassigned and other-firm members. The five-minute human presentation remains untimed. |
| Documentation | PASS | Checked the transcription against all four PDF pages, reconciled page 4 with D01–D14, parsed JSON, checked case-sensitive links, configuration names and capacity math, and rendered both Mermaid diagrams in headless Chrome. |
| Public operation | BLOCKED | D01 needs an approved always-on host with a persistent database, private storage, worker, OCR and HTTPS at zero spend. |
| Release checks | NOT RUN | Docker runtime, public clone, deployed revision match, independent reviewer access, release privacy audit, ongoing availability and submission. |

### Phase 08 verification

| Check | Result | Reproduction and evidence |
| --- | --- | --- |
| Synthetic and browser suites | PASS | `.\.venv\Scripts\python.exe app\verify.py` passed 58/58 in 163.343 seconds. The post-restart Chrome run passed eight scenarios, including delayed chat during a client switch, foreign denial and timeout recovery. No skips in either run. |
| Private input runner | PASS | `evaluation/fixtures.py` scored 101/101 groups through scoped Django requests and separate native worker processes. All 15 ZIP entries matched the directory reader by digest. 14 Ready, 48 pages, one expected unreadable input. Test database and temporary storage removed. |
| Extraction | PASS | 113/113 complete invoice and credit rows, 173/173 register lines, 48/48 header values and locations. Seven ink notes and two unresolved marks. After fixing colour separation and bounded punctuation review the earlier footer and overlap failures passed 1/1 and 3/3 on fresh extraction. |
| Ranked evidence | PASS | 21 calls, 102/102 citation occurrences. Checked original questions, paraphrases, unsupported claims, filtered and missing evidence, explicit links, reranking after publication and two firms during active OCR. Four warm repeats. [Timing sample](EVALUATION.md#local-timings-and-reuse). |
| Synthetic regressions | PASS | `app/desk/test_review.py` covers a new owner and vendor, inert markup, 60 denied requests, same-name replacements, absent product qualifiers and conflicting deadlines. Repeated supplier phrasing and partial qualifiers fixed in `answers.py`. |
| Native persistence | PASS | Restarted the web process, worker and PostgreSQL. The existing demo retained 16 jobs, 15 Ready revisions, 49 page images and 1,645 active chunks with matching IDs, versions and file hashes. These are distinct from the disposable evaluation corpus. |
| Release | BLOCKED | Public HTTPS still requires an authorized free persistent host. Docker runtime, clean release checkout, public repository, release audit and final submission remain NOT RUN. |

### Phase 07 verification

| Check | Result | Reproduction and evidence |
| --- | --- | --- |
| Native web and worker | PASS | `.\.venv\Scripts\python.exe app\verify.py` passed 51 tests. Extended `test_jobs.py` and `test_chat.py` with scoped counts, links, restricted views and retry controls. Verified indexing and bounded manual retry in the synchronized HTTP test. |
| Browser journey | PASS | Chrome with Playwright at 1440×900, 1280×800, 768×1024, 390×844 and 320×720. Keyboard picker, five-file batch, live queue, duplicates, failed file, replacement dialog, list filters, inspector, keyword search, chat and history worked. The first batch added two files to the recovery workspace and recognized three duplicates. A repeat reused all five. |
| Invoice review | PASS | Select the printed total to highlight its source. Scanned bill showed 3,250.00 printed, 3,240.00 computed, 10.00 difference. Timber difference 75.00 on p2. Reviewed the readable freight note and the separate unresolved mark. A new layout showed a missing unit beside a real zero. |
| Navigation | PASS | `inspector.js` kept sticky headings and the row selector during register scrolling. Row 173 opened p7. Agreement §13.2 and §1.2 opened p13 and p1. Eleven sampled overlays differed by less than 0.31 CSS pixels from the transformed stored boxes, including the rotated JPEG at two zoom levels. This measures viewer alignment, not OCR accuracy. |
| Reset and denial | PASS | Held actual chat responses in the browser. Changing scope cleared the question. Switching to another assigned client removed the old workspace before the destination arrived. Back navigation stayed clean. A restricted user saw a supporting crop only. A foreign session received 404 without a filename. A 20-second timeout offered a successful retry. |
| Readability and requests | PASS | No page overflow in sampled views. Measured enabled text on solid backgrounds in 19 browser captures, minimum 5.32 to 1. No unexpected console or HTTP errors. Observed upload, 13 extraction requests, 16 page image responses, search, seven chat responses and history in the final run. Screenshots stay local. |
| Remaining | NOT RUN | Physical phones, screen readers, browsers other than Chrome and Docker runtime. Narrow views need horizontal scrolling inside dense tables. Hosted HTTPS remains BLOCKED under D01. |

### Phase 06 verification

| Check | Result | Reproduction and evidence |
| --- | --- | --- |
| Scoped retrieval | PASS | `.\.venv\Scripts\python.exe app\manage.py test desk.test_chat --noinput -v 1` passed seven cases. Unknown, missing, duplicate, non-Ready and foreign filters cannot widen scope. Revocation before lookup and during retrieval denied. |
| Real source checks | PASS | Ten browser cases, excluding the warm repeat. 41/41 citation occurrences matched their authorized page transcription and expected document/page. All 20 distinct staff links opened with highlights and all 20 cross-firm replays returned 404. Checked the restricted crop and history separately. These measure the selected sample. |
| Top retrieval | PASS | Both steel questions ranked their own invoice's first steel row on page 1. The multi-item query's first three hits represented safety footwear, timber and steel. The delayed shipment question and paraphrase ranked §13.2 on page 13 first, with §1.2 on page 1 as earlier evidence. The log row ranked first on page 2. |
| Legal entity and absence | PASS | Bill-only identified the seller and manufacturer and withheld the manufacturer's tax ID. After the matching registration published, the same question included separate legal-name and identifier anchors. A different legal entity using the same trade name failed the link. The insurer question returned the absence message and no citations. |
| Reuse | PASS | One local browser sample took 162.71 ms on MISS and 57.91 ms on HIT, including verification. A test forbade ranking on HIT. Filter, version, role, regrant, model/config and expiry checks passed. One real notice alone gave MISS then HIT. While the agreement was queued the unsupported result stayed a HIT. Publication forced a MISS and supplied the deadline. |
| Exception and conflict | PASS | An unfamiliar third-page provision set seven working days and superseded an earlier 40-day rule. Separate conflicting five- and nine-day rules showed both sources and unresolved precedence. Tampered source metadata failed validation. |
| Deployment | BLOCKED | D01 still needs an approved persistent ₹0 host. Docker runtime remains NOT RUN. |

Earlier sections below document their own phase's scope.

### Phase 05 verification

| Check | Result | Reproduction and evidence |
| --- | --- | --- |
| Native pipeline | PASS | `.\.venv\Scripts\python.exe app\verify.py` passed all 43 tests including 10 in `app/desk/test_jobs.py`. Applied migration 0003. No pending model changes. |
| Browser timing | PASS | From a local Chrome upload click to the ID receipt and then to the worker finish timestamp, a two-page scan took 81 ms and 11.399 s respectively. A 24-page agreement took 66 ms and 2.630 s. Individual observations include polling, queue and machine load in their respective paths. |
| Transitions and visibility | PASS | Queued/extract → Processing/extract → Processing/index → Ready/index. During real OCR, Ready keywords remained searchable by both the uploading practice and a different practice. Pending text appeared only after publication. Opened a highlighted section on page 13. |
| Crash and timeout | PASS | A separate process committed a claim then exited abruptly. Test advanced expiry and due timestamps, reclaimed and finished on attempt 2. Competing claim test produced one owner. Stale renewal and publication failed. Timeout, 10 s and 60 s backoffs and three-attempt ceiling verified. |
| Partial index recovery | PASS | A test-only barrier held a committed first chunk of two. No new hit. Failed/index removed the staged generation. Authorized retry followed Queued → Processing/extract → Processing/index → Ready. One new active generation, two new chunks and one version increment. Three documents and three jobs across two clients finished with four active chunks. |
| Restart and integrity | PASS | Stopped native web, worker and PostgreSQL. After restart the same eight jobs and documents retained seven Ready revisions, 33 page image hashes, eight original hashes and 1,102 active chunks. One damaged PDF stayed Failed/extract with zero chunks. Repeated browser submissions returned existing IDs. |
| Isolation and limits | PASS | Tested upload, status, retry, keyword search, JSON, page HTML and private PNG with unassigned, revoked, restricted and foreign sessions. Rechecked access at claim and publication. Raced distinct PDFs for slot 50. Duplicates at the limit reused the job. Separate 50-image cap verified. |
| Remaining platform checks | NOT RUN | Docker execution pending. D01 public HTTPS remains BLOCKED without an approved free persistent host. See Phase 06 for ranked questions and cache tests. |

The following earlier verification sections record the state at each milestone.

### Phase 04 verification

| Check | Result | Reproduction and evidence |
| --- | --- | --- |
| Local build and tests | PASS | [PowerShell setup and command](README.md#local-extraction). All 11 tests in `app/desk/test_extraction.py` and all 33 regressions via `.\.venv\Scripts\python.exe app\verify.py` passed. Covered reordered columns, null, zero, tax, discount, rotation, overlapping text layers, continuation, signs, validation and rejection. |
| Source integrity and isolation | PASS | Compared all 15 input hashes with the original archive. Read 14/14 supported, intact documents over 48 pages. Damaged PDF returned `unreadable_document` without JSON. Two generated PDFs also validated. Reports stayed private. Worker retries are pending. |
| Register and invoice recall | PASS | Independent pdfplumber page and full-row comparison matched all 173 register lines, including 21 signed credits, 20 amendments and 12/12 rows bordering the six breaks. Seven complete invoices or credits retained 113/113 rows. Checked 83 native SKU rows, 24 scanned item rows and six short invoice rows. Partial copies were scored separately. |
| Selected values | PASS | 48/48 exact field checks, 11/11 cited field pages, 168/168 normalized timber PDF cells, 112/112 per single-page variant and 24/24 short invoice cells. No final total inferred on partial copies. |
| Notes and marks | PASS | Compared manually transcribed log cells on page 2, 56/56. All seven sampled ink notes matched, counting copies. Both ambiguous regions stayed untranscribed with review boxes. These samples do not estimate general handwriting accuracy. |
| Printed OCR detail | FAIL | One of three overlapping control lines matched exactly. The scanned PDF and rotated JPEG lost punctuation or spacing. The registration effective date matched, but its small footer lost the final digit (0/1 exact). Inspect these highlighted regions before relying on them. |
| Document navigation | PASS | 120/120 numbered agreement subsections on their expected pages, including §13.2 on page 13. Inspected overlay samples for each category. Chrome verified the total warning, deep heading, unresolved mark and rotated number links offline. |
| Unfamiliar documents | PASS | A new invoice with changed parties, reordered pricing, a missing unit, real zero, discount, different tax and instruction-like text balanced. A mixed PDF kept the digital heading and one copy of the embedded line. |
| Future delivery | NOT RUN | Route the service through authorized document jobs with scoped revisions, cancellation, resource deadlines and recovery tests. Verify the client viewer and repeat the measurement on unseen inputs before release. |

### Phase 03 verification

| Check | Result | Reproduction and evidence |
| --- | --- | --- |
| Native regression | PASS | `.\.venv\Scripts\python.exe app\verify.py` passed 22 tests including 13 in `app/desk/test_scope.py`. Migrations current. PostgreSQL denied both directions of a cross-firm assignment. Two simultaneous grants to different clients for one restricted user returned one redirect and one 409. |
| Demo setup and access | PASS | [Protected Windows setup](README.md#try-the-two-practices) created two firms, three clients and nine members. Rerun preserved grants. Collision test rolled back without adopting an existing account. No login data in command output. |
| Live sessions | PASS | Separate Chrome contexts opened the same Juniper link. Assigned users received 200. Meridian-only, unassigned A, Cedar B and new namesake signup received 404. Admin grant then removal changed one session from 404 to 200 to 404. Restricted Juniper user received 403 on management and 404 on Meridian. |
| Switch and reset | PASS | One accountant kept Juniper and Meridian in independent tabs. A temporary draft DOM node was absent after a switch and history return. Mobile client view showed only the allowed workspace. See the later browser and route checks for chat, previews and late replies. |

### Access regression coverage

The access suites in `app/desk/` test assigned sessions and replay URLs after revocation, under unrelated signups, as unassigned members and from other firms. The tests check mismatched parent IDs, response bodies, side effects and restricted actions against the [role matrix](LLD/README.md#permissions).

| ID and phase | Actions under the firm/client prefix | Additional regression | Result |
| --- | --- | --- | --- |
| A04, A05 · 05 | POST `uploads/` | Reject forged scope, recheck uploader in worker and hide another uploader's duplicate metadata | PASS |
| A04, A05 · 05 | GET `jobs/{id}/`, POST `jobs/{id}/retry/` | Client users see only their own status. No client retry. Failed authorization cannot enqueue work | PASS |
| A05 · 05 | Document list, keyword search, extraction JSON, page and image | Scoped staff reads, parent and revision mismatch, revoked and foreign sessions in `app/desk/test_jobs.py` | PASS |
| A05 · 07 | Original file download | Disabled. The viewer uses authorized page images or cited crops. Check full and range requests if raw download is ever enabled | NOT RUN |
| A04–A06 · 06 | POST `chat/`, document filter, search and cached answer | Require selected scope before ranking, cache read and response. Reject a foreign document or conversation. Repeat the steel question in two sessions | PASS |
| A04–A06 · 06–07 | GET `conversations/{id}/` and history list | Require conversation ownership. Switch while a response is pending. Check late results, prior context and drafts stay out of the new view | PASS |
| A04–A06 · 06–07 | Page, preview, crop, anchor and citation links | Bind each nested object to the same document and revision. Verified restricted crops, replay after revocation and reset during navigation | PASS |

### Phase 02 verification

| Check | Result | Reproduction and evidence |
| --- | --- | --- |
| Clean native installation and migrations | PASS | [PowerShell quickstart](README.md). Hash-locked CPython 3.13 packages in an empty environment, PostgreSQL 17.12, migrations applied, no model drift. |
| Accounts, session protection and private storage | PASS | `.\.venv\Scripts\python.exe app\verify.py` discovers the full suite under `app/`. All nine PostgreSQL tests passed with Docker absent from PATH, including signup rollback, CSRF, revoked access, private file denial and tampering. |
| Real job and restart | PASS | `app/desk/probes.py` and `app/desk/management/commands/worker.py`. After a full native restart, the same owner, job ID, timestamps and checksum remained. Rechecked the saved file and ran another job over HTTP. The separate worker completed PDF rendering and OCR, and a fresh login confirmed the checksum. |
| Static packaging checks | PASS | Compose configuration previously validated. One build context under `app/`, matching images for web and worker, private volumes, locked Linux x64 and ARM64 wheels resolved. |
| Docker runtime | NOT RUN | **PENDING** while Docker Desktop is unavailable. Preserve `app/Dockerfile` and `compose.yaml`. Build, run the suite, recreate containers and verify data and worker recovery on a working engine. |
| Private staging | BLOCKED | [Hosting decision](HLD/README.md#portable-deployment-at-zero-hosting-spend). Need access to an approved ₹0 always-on host with persistent disk. Hosted OCR, private storage, restart and public HTTPS remain unverified. |
| Document ingestion and retrieval | NOT RUN | The synthetic check uses PDFium and Tesseract. It does not measure invoice accuracy, client permissions or document processing. |

| Group | Weight | Focus |
| --- | ---: | --- |
| A | 20% | Firm and client access and full-stack workflows |
| E | 20% | Extraction, table structure and evidence |
| B | 25% | Background processing, reliability and scale |
| R | 15% | Retrieval, citations and honest abstention |
| D | 20% | Deployment, evaluation and design documentation |

Each ID stays stable as the implementation evolves. The group is the primary scoring area, not a separate weight for each row. **Isolation is mandatory** across all groups. Phases are 01 design, 02 runnable stack and hosting probe, 03 access, 04 extraction, 05 jobs, 06 search, 07 reviewer interface, 08 evaluation, 09 documentation and 10 release. The Django package is `app/desk/`. Each proof entry describes an observed check or names the remaining verification.

- **PASS** means the stated check was verified. A design check covers the proposal only.
- **NOT RUN** means no implementation evidence yet. **BLOCKED** identifies a specific missing prerequisite. **FAIL** records a check that ran and disagreed with its expectation.

## Page 1 · Practice boundaries and example questions

| ID | Page / requirement | Group | Phase | Implementation path | Test or demo proof | Status |
| --- | --- | --- | --- | --- | --- | --- |
| T01 | 1 · Finish within 48 hours from original receipt | D | 01, 10 | Private release record | Compare actual submission timestamp with confirmed invitation deadline | NOT RUN |
| T02 | 1 · Submit using the invitation form | D | 10 | Private submission form | Candidate checks live URL, public source URL, exact revision and any private demo access details in the form | NOT RUN |
| A01 | 1 · Independent signup and one-person or team practice | A | 02 | `app/desk/accounts.py`, `app/desk/tests.py` | Two signups produced independent owners despite a supplied firm ID. Failed membership creation rolled back user and firm. See A02 for team assignment | PASS |
| A02 | 1 · Owner/admin creates clients and assigns people | A | 03 | `app/desk/access.py`, `app/desk/views.py` | Both roles created clients, received explicit assignments and changed access. Foreign members, inactive targets and non-admin writes rejected | PASS |
| A03 | 1 · Switch only between assigned clients and show active firm and client | A | 03, 07 | `app/desk/templates/client.html`, `app/desk/test_scope.py` | Verified practice, role, assigned switcher and denial in separate sessions. Checked live switching between two clients after redesign | PASS |
| A04 | 1 · Granted client user can upload and chat only within their client | A | 03, 05–07 | `app/desk/chat.py` | Restricted session can upload, chat and view its own source crop. Staff browsing and arbitrary crops denied | PASS |
| A05 | 1, 4 · Mandatory server checks for files, job status, extracted data, exports and citation links | A | 03–08 | `app/desk/test_chat.py` | Checked assignment, current role, parent IDs, owner, document, revision, cache and citation replay. Retest any new endpoints | PASS |
| A06 | 1 · Search, history and context stay isolated on switch | A | 03, 06–07 | `app/desk/templates/workspace.js`, `questions.js` | Scoped endpoints reject a turn under another client. Held responses confirmed filter reset, client switch and Back without stale text or previews | PASS |
| A07 | 1 · Batch upload, up to 50 PDFs per workspace plus PNG and JPEG | A | 05, 07 | `app/desk/uploads.py` | 50 PDFs accepted, concurrent 51st rejected. Independent 50 images. Mixed batch, JPEG and PNG verified | PASS |
| A08 | 1, 4 · Add unfamiliar clients and vendors without code changes | A | 03–08 | `app/desk/test_review.py` | New owner created a client and uploaded a generated GBP invoice with reordered columns. Separate same-name replacement produced a different vendor and total | PASS |
| Q01 | 1 · Juniper Transit suppliers for steel stock, timber and safety shoes, plus timber supplier GSTIN | R | 06, 08 | `app/desk/answers.py` | All three sellers matched page 1 item rows and seller fields. Timber identifier matched the timber seller only | PASS |
| Q02 | 1 · Meridian Venue Works steel seller, manufacturer and manufacturer GSTIN | R | 06, 08 | `app/desk/answers.py` | Matched bill seller and manufacturer separately. Legal name equality admitted registration evidence only when included | PASS |
| Q03 | 1 · Cedar Fulfilment delayed temperature-controlled shipment deadline and source | R | 06, 08 | `app/desk/answers.py` | Notice-only appropriately withheld deadline. Agreement §13.2 p13 overrode §1.2 p1. Notice p1 explained separately | PASS |

## Page 2 · Extraction and traceability

| ID | Page / requirement | Group | Phase | Implementation path | Test or demo proof | Status |
| --- | --- | --- | --- | --- | --- | --- |
| E01 | 2 · PDF, PNG and JPEG, varied layouts and the 24-page agreement | E | 04 | `app/desk/extraction/pages.py` | All 48 readable fixture pages, 24/24 agreement pages, PNG, rotated JPEG, hybrid PDF and reordered invoice decoded | PASS |
| E02 | 2 · Document limits and reject unsupported, oversized or unreadable input clearly | E | 04, 05, 09 | `app/desk/uploads.py` | Signature and limit errors reported by position. Damaged PDF isolated with safe unreadable_document status. See README for worker bounds | PASS |
| E03 | 2 · Page transcription in meaningful reading and column order | E | 04 | `app/desk/extraction/layout.py` | Checked adjacent seller and buyer columns, parallel prose, register order, notice and agreement anchors. See remaining print errors above | PASS |
| E04 | 2, 3 · Preserve headers, rows, totals and page-spanning groups | E | 04, 08 | `app/desk/extraction/tables.py` | Independent full-row comparison of 173/173 register rows and 83/83 native SKU rows. Seven actual register headers. Headerless continuation test passed | PASS |
| E05 | 2 · Recognize legible scanned and mixed pages, including a readable handwritten note | E | 04 | `app/desk/extraction/ocr.py` | Measured 56/56 mixed log cells and 7/7 note instances including copies. Minor printed text errors recorded above | PASS |
| E06 | 2 · Flag ambiguous or illegible regions for review | E | 04, 07 | `app/desk/extraction/blocks.py` | Two untranscribed marks have box-only warnings. Opened the scanned invoice warning in desktop and stacked review | PASS |
| E07 | 2 · Vendor, invoice number, date, currency, line items and displayed total | E | 04 | `app/desk/extraction/invoice.py` | 48/48 sampled fields across seven complete bills or credits and one registration. Kept two distinct organizations and their identifiers separate | PASS |
| E08 | 2 · Description, quantity, unit price and amount when present. Distinguish missing from zero | E | 04 | `app/desk/extraction/tables.py` | Verified 24/24 short invoice cells, 168/168 normalized scan cells, signed credits, omitted unit and genuine zero on new layout | PASS |
| E09 | 2 · Report discrepancies without replacing the printed total | E | 04 | `app/desk/extraction/invoice.py` | Two positive differences of INR 10 and INR 75. Handling-inclusive example balanced. Tested both sides of the one-paisa tolerance | PASS |
| E10 | 2 · Each field, row and flagged region has document ID, 1-based page and verifiable location | E | 04, 07 | `app/desk/extraction/schema.py` | Validated every output, inspected categories and tested inverse rotation. 11/11 sampled field pages and four offline browser jumps passed | PASS |
| E11 | 2 · Inspect transcription, structured data and warnings. Provide JSON export or documented response | E | 04, 07, 09 | `app/desk/documents.py` | Opened authorized transcript, highlighted source and 24-page extraction JSON. Rejected mismatched revisions and denied foreign access | PASS |
| E12 | 2 · Explain clean text, dense tables and difficult image routing plus expensive steps and failures | E | 04, 09 | `app/desk/extraction/pages.py` | [Routing and limits](README.md#local-extraction) verified against native, image, mixed and damaged files. No external inference. Worker timeout regression in `test_jobs.py` | PASS |

## Page 2 · Background work and production design

| ID | Page / requirement | Group | Phase | Implementation path | Test or demo proof | Status |
| --- | --- | --- | --- | --- | --- | --- |
| B01 | 2 · Acknowledge a valid upload with stable IDs before transcription or indexing | B | 05 | `app/desk/uploads.py` | IDs observed before processing and retained across native restart. See timings above | PASS |
| B02 | 2 · Show Queued, Processing, Ready and Failed with extraction or indexing stage | B | 05, 07 | `app/desk/templates/jobs.html` | Verified queue, error and recovery controls, distinct extraction and indexing failures and timestamped history | PASS |
| B03 | 2 · Search old Ready data during work and publish new data only when complete | B | 05, 06, 08 | `app/desk/documents.py`, `evaluation/fixtures.py` | Both firms answered ranked questions during actual OCR. Partial index rollback and old keyword results verified separately | PASS |
| B04 | 2 · Deduplicate bytes within workspace, irrespective of filename | B | 05 | `app/desk/uploads.py` | Two concurrent requests for identical bytes produced one record. Same name with new bytes and independent client produced new IDs | PASS |
| B05 | 2 · Safe retry after partial writes | B | 05, 08 | `app/desk/jobs.py` | Transient error after committed partial write followed by one safe retry. Single active revision and expected passage count | PASS |
| B06 | 2 · Broken input or failed step cannot block others | B | 05 | `app/desk/management/commands/worker.py` | Broken PDF failed extraction alongside three successful live documents, including two different image formats | PASS |
| B07 | 2 · Persist state and explain bounded retries and restart behavior | B | 05, 09 | `app/desk/test_jobs.py` | Worker crash, takeover, stale owner, timeout, exhaustion, integrity failure and full native restart verified | PASS |
| B08 | 2, 4 · Estimate active users, inflow and queries for thousands of users | B | 01 | `HLD/README.md` | Capacity table gives users, firms, documents/hour, pages and peak queries/s as assumptions | PASS |
| B09 | 2, 4 · Plan independent scaling, queue and query signals, shared-resource limits | B | 01 | `HLD/README.md` | Capacity plan separates web, OCR and storage, gives queue age and p95 triggers with responses | PASS |
| B10 | 2, 4 · Bound OCR fairly across firms and handle slow or absent dependencies | B | 01 | `HLD/README.md` | Fairness section specifies rotation, checkpoints, concurrency, timeouts and failure containment | PASS |
| B11 | 2, 4 · Explain storage, indexing and cost choices | B | 01 | `HLD/README.md` | Two trade-offs cover PostgreSQL contention, search recall, local disk, CPU and recovery | PASS |

## Page 3 · Retrieval and evidence

| ID | Page / requirement | Group | Phase | Implementation path | Test or demo proof | Status |
| --- | --- | --- | --- | --- | --- | --- |
| R01 | 3 · Plain-language chat and ranked evidence restricted to authorized firm, selected client and Ready documents | R | 06 | `app/desk/retrieval.py` | Scoped Ready candidates, assigned chat and same query across isolated workspaces verified | PASS |
| R02 | 3 · Ask one document or all Ready documents | R | 06, 07 | `app/desk/chat.py` | One-document versus all Ready verified in Chrome. Pending selection 409. Invalid selection cannot expand | PASS |
| R03 | 3 · Return answer, supporting passage, parent section or context and navigable document/page citation | R | 06, 07 | `app/desk/chat.py` | Verified quoted slices, page context and 20 distinct staff source links plus restricted evidence | PASS |
| R04 | 3 · Distinguish bill-to, seller, manufacturer and GST registrant | R | 06, 08 | `app/desk/answers.py` | Checked seller, buyer, manufacturer, registrant and trade name independently. Unrelated registration rejected | PASS |
| R05 | 3 · Find a buried line or clause despite similar early language | R | 06 | `app/desk/passages.py` | Two phrasings ranked the buried exception first. Checked another exception in a generated three-page document | PASS |
| R06 | 3 · Explicit no-answer when support is missing | R | 06 | `app/desk/answers.py` | Missing policy and unsupported GSTIN withheld. Mixed supported and unsupported question tested | PASS |
| R07 | 3 · Disclose conflicting or amended passages and explain which applies | R | 06 | `app/desk/answers.py` | Explicit override and unresolved duration conflict cases passed. Complex amendments still require review | PASS |
| R08 | 3 · Reuse real search work with visible fresh and reused paths | R | 06, 08 | `app/desk/retrieval.py` | Chrome MISS → HIT. Verified no reranking on HIT. Measured server times above | PASS |
| R09 | 3 · Document cache scope, key, bound and invalidation | R | 06, 09 | `app/desk/test_chat.py` | 120 seconds, 256 entries, authorized re-fetch, publication race, expiring keys and assignment changes verified | PASS |
| R10 | 3 · Functional upload, status, inspection, search and original evidence viewer | A | 07 | `app/desk/templates/client.html`, `inspector.js` | Chrome journey above, including warning, failure, timeout and original page highlighting | PASS |

## Page 3 · Five demonstrations

Use the supplied fictional files through the real upload workflow. The three named clients get separate workspaces. OCR and recovery inputs are test cases. Add only authorized, redacted or synthetic material. No application lookup of expected results is allowed.

| ID | Page / requirement | Group | Phase | Implementation path | Test or demo proof | Status |
| --- | --- | --- | --- | --- | --- | --- |
| M01 | 3 · Demo 1, selectable and scanned invoices | E | 04, 07, 08 | `app/desk/test_extraction.py`, `app/desk/templates/inspector.js` | Real upload and browser inspection of selectable and scanned invoices, totals, structured rows, readable freight note and highlighted unresolved ink | PASS |
| M02 | 3 · Demo 2, deep agreement evidence and abstention | R | 06–08 | `app/desk/test_chat.py` | Opened page 13 evidence for the qualifying rule. Missing insurer identifier had no invented citation | PASS |
| M03 | 3 · Demo 3, concurrent search, new visibility, duplicate and bad file | B | 05–08 | `app/desk/test_jobs.py` | Live keyword demonstration passed including overlap, publication, repeated bytes and damaged neighbor. Reproduced with real OCR and two practices | PASS |
| M04 | 3 · Demo 4, at least six repeatable checks across extraction, retrieval and recovery | D | 08 | `app/desk/test_review.py`, `evaluation/fixtures.py`, `EVALUATION.md` | Ten individual synthetic cases plus a measured supplied ZIP run, including invalidation, review notes and failures before fixes | PASS |
| M05 | 3 · Demo 5, two independent firms and at least two clients in one firm | A | 03, 05–08 | `app/desk/test_chat.py` | Two steel queries returned different cited sellers. Other-firm replay denied. Phase 05 showed simultaneous Ready search during another firm's processing | PASS |

## Page 4 · Submission, safeguards and review

| ID | Page / requirement | Group | Phase | Implementation path | Test or demo proof | Status |
| --- | --- | --- | --- | --- | --- | --- |
| D01 | 2, 4 · Deploy a working prototype with a public HTTPS URL, independently usable without installation or an access request | D | 02, 10 | `README.md`, host services or `app/Dockerfile` and `compose.yaml` | Native worker and restart passed. Need an authorized host, external session, persistent storage, OCR and search on the live URL | BLOCKED |
| D02 | 4 · Put any temporary reviewer credentials only in the private form | D | 10 | Private submission form | Test temporary login in a fresh session and verify no secrets in source, logs or screenshots | NOT RUN |
| D03 | 4 · Public GitHub repository with full reviewed source, URL and exact SHA or release tag | D | 10 | Public release and private form | Compare anonymous clone revision with deployed version. Confirm both design folders at that revision | NOT RUN |
| D04 | 4 · Reproducible dependency setup, safe example configuration, README, local and test commands | D | 02, 09 | `README.md`, `.env.example`, `app/requirements.lock` | Clean native bootstrap and all 58 tests passed with no private inputs. Public clone check tracked in D03 | PASS |
| D05 | 4 · Publish an accurate API or output contract | D | 09 | `LLD/README.md`, `README.md` | Live HTTP verification and comparison of sample responses with the implemented handlers. See Phase 09 above | PASS |
| D06 | 4 · Top-level `HLD/` with system diagram, firm/client boundaries and production plan | D | 01, 09 | `HLD/README.md` | Rendered the running architecture. Verified assumed OCR demand, headroom and 50-minute recovery example against B08–B11 | PASS |
| D07 | 4 · Top-level `LLD/` with data model, access, API, states, retries, deduplication, citations and sequence | D | 01, 09 | `LLD/README.md` | Rendered the upload, failure, retry and search sequence. Checked migrations, roles, routes, lease, activation and evidence mappings | PASS |
| D08 | 4 · Keep all high- and low-level design material within the respective top-level folders in the same release | D | 09, 10 | `HLD/`, `LLD/` | Exact local paths, internal links and renders verified. Confirm both folders and diagrams on the eventual public revision | NOT RUN |
| D09 | 4 · Repeatable evaluation, implementation note and precise incomplete areas | D | 08, 09 | `EVALUATION.md`, `README.md` | Reproduced the checks, separated injected faults and live evidence, documented limits and next fix. Release-specific checks remain open separately | PASS |
| D10 | 4 · Keep demo and repository available after submission | D | 10 | Host and public GitHub | Confirm external access after restart, plan review-period checks and record availability risks | NOT RUN |
| D11 | 4 · Free-tier and CPU operation are sufficient. Billing and subscriptions are out of scope | D | 02, 10 | `HLD/README.md`, hosting settings | Native CPU probe passed. Verify actual host resources fit the ₹0 limit for the entire review period | NOT RUN |
| D12 | 3, 4 · Protect secrets and personal or confidential material in repository, demo and logs | D | 02–10 | `.gitignore`, `app/.dockerignore`, `app/config/settings.py` | Local routes and build inputs checked. Audit release history, image, demo responses and logs. Redact samples before upload. Keep secrets server-side | NOT RUN |
| D13 | 3, 4 · Treat uploads as untrusted data and work on unfamiliar documents without hard-coded results | A | 04–08 | `app/desk/test_review.py` | Verified escaped markup, ignored instruction-like text, withheld unsupported answers, a different vendor, a page 2 exception and a conflicting rider. Fixture expectations live outside the app | PASS |
| D14 | 4 · Disclose actual tools and APIs in README and be ready to explain and modify the code | D | 09, 10 | `README.md` | [Implementation and tools](README.md#implementation-and-tools) covers Codex, OCR, services and data flow. Clean tests reproduced changed vendor, total and cited evidence | PASS |

## Exit review

| Brief page | Coverage checked against the original |
| --- | --- |
| 1 | T01–T02, A01–A08 and Q01–Q03 cover timing, onboarding, client scope, upload limits and all example questions. |
| 2 | E01–E12 and B01–B11 cover extraction, source links, processing, recovery and scale. D01 covers the deployed prototype. |
| 3 | R01–R10 and M01–M05 cover evidence, reuse, interface and all demonstrations. D12–D13 cover safe and varied samples. |
| 4 | D01–D14 plus A05, A08, B08–B11 and the scoring table cover release contents, privacy, weighting and mandatory isolation. |

**Release evidence still needed** · Authorized demo HTTPS URL, private temporary access, public GitHub URL, exact deployed SHA or tag, independent checkout, access and persistence checks, privacy review and submission receipt. The local verification revision is not a release identifier.
