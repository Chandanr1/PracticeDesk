# Practice Desk · Low-level design

This is the native prototype's contract. [Architecture and scale](../HLD/README.md) · [Run and test](../README.md) · [Measured cases](../EVALUATION.md).

## Implemented account and practice routes

[Router](../app/config/urls.py) · [Forms](../app/desk/accounts.py) · [Views](../app/desk/views.py) · [Settings](../app/config/settings.py)

Use a Django session cookie and the rendered CSRF token on every POST, either as `csrfmiddlewaretoken` or the `X-CSRFToken` header. Unless specified, POST bodies are form encoded. Anonymous protected requests redirect to login. Invalid CSRF gives 403. Method-restricted views return 405 for unsupported methods. HTML forms return inline validation errors. JSON clients must also handle redirects and HTML error pages. Both cookies are HttpOnly and SameSite Lax. The session expires on browser close with an eight-hour age limit. Configuring `PUBLIC_HOST` enables secure cookies, HTTPS redirect and proxy scheme handling.

| Browser method and path | Request and outcome |
| --- | --- |
| GET `/` | Redirect to `/workspace/`. |
| GET `/healthz/` | SQL connectivity check. 200 `{"status":"ok"}` or 503 `{"status":"unavailable"}`. Worker health is separate. |
| GET / POST `/signup/` | `firm_name` (2–100), `username` (3–40), `password1` and `password2`. Lowercase unique username. One transaction creates a user, a fresh firm and an active owner membership. Login then redirect. No firm join parameter. |
| GET / POST `/login/`, POST `/logout/` | Username and password establish the session. Default redirect to workspace. Logout clears the session and redirects to login. |
| GET `/workspace/` | Single active membership opens the overview. Multiple memberships give a chooser. None gives 404. |
| GET `/firms/{firm_id}/` | Membership overview with role and assigned clients. Managers also see their latest system check. |
| POST `/checks/` or `/firms/{firm_id}/checks/` | Managers enqueue or reuse their pending check and redirect. Short form requires exactly one active membership. |
| GET / POST `/firms/{firm_id}/clients/` | Managers list the practice directory. Post `name` (up to 100). Normalize whitespace and create client plus creator grant atomically. Redirect to roster or show duplicate error. |
| GET / POST `/firms/{firm_id}/clients/{client_id}/access/` | Managers read roster or submit positive integer `member_id` and `change=assign` or `change=remove`. Lock actor and target in ID order and recheck permissions. Success redirects. Second client for a restricted member gives 409. Invalid or foreign target gives 404. |
| GET `/firms/{firm_id}/clients/{client_id}/` | Assigned workspace HTML and queue. Pending jobs trigger refreshes of the same URL about every 2.2 s. Staff see published warning counts. A client user sees only their uploads. |

[Probe jobs](../app/desk/probes.py) have one pending row per membership, enforced by a partial unique constraint. A lock protects claim. A manager's synthetic PDF passes through PDFium, Tesseract and private storage. The overview verifies the checksum. The separate probe states are queued, running, completed and failed. Abandoned running probes fail after two minutes when polled.

## Scope and identity

[Models](../app/desk/models.py) · Migrations for [identity and checks](../app/desk/migrations/0001_initial.py), [grants](../app/desk/migrations/0002_practice_access.py), [document jobs](../app/desk/migrations/0003_document_queue.py) and [retrieval](../app/desk/migrations/0004_chat_passages.py).

Firm, client, document, job, revision and turn IDs are UUIDs. Membership, assignment, event and chunk keys are integers. The URL identifies an object. Access comes from the current authenticated user, active membership, client assignment and action.

| Entity | Keys and important fields | Invariant |
| --- | --- | --- |
| User, Firm, Membership | Django user, firm, role, active | Unique (user, firm), checked role and nonempty firm name. Signup creates a new firm with an owner. Joining another firm requires an explicit grant. |
| Client, Assignment | Client UUID, firm, name. An assignment row represents a grant. Remove the row to revoke. `index_version` advances on publication. | Unique (membership, client) and case-insensitive client name per firm. Two PostgreSQL composite foreign keys bind both parents to the same firm. Creator receives a grant. Lock the target membership before enforcing the single-client limit. |
| Document | UUID, client, uploader membership, display name, digest, size, detected kind | Unique (client, digest). Client UUID determines firm. Private original path uses client and document UUIDs. |
| Job, JobEvent | One job UUID per document with state, stage, attempt, due time, lease token, expiry and active revision. Many timestamped events per job. | Lock the job for each transition. Only Processing has a lease. Only Ready has an active revision. |
| Revision | UUID equal to attempt token, document, validated JSON including ordered pages, tables, fields and warnings | Unpublished until active. Previews use client, generation and page number. Page numbers start at 1. |
| Nested anchors, fields, rows, warnings | Page, source rectangle or text span, reading order, raw and normalized value, confidence, extraction method, reason | Every observed field, row, cell and review region has an anchor. Preserve header links and row order. All anchor references must belong to the same revision. |
| Chunk | Revision, ordinal, page, section, passage, anchor including block ID | Unique (revision, ordinal). Two GIN indexes over simple text vectors for passage and enriched terms. Search only an active Ready revision. |
| Turn | Assignment, optional selected document, question, claims with cited chunk IDs, publication version and creation time | Removing the assignment removes its history. Membership, user and tenant follow the assignment. No shared active conversation. |

PostgreSQL enforces assignment parent consistency, digest uniqueness, one job per document and the state checks for a lease and active revision. Indexes cover (state, due), (state, expires) and (assignment, descending turn creation). The single-client rule, uploader scope, active revision ownership and selected document scope also require service checks. Raw writes bypass those checks. Revoking a grant deletes its turns through Django's cascade. Deactivating a membership prevents access without deleting records.

The supported onboarding path is assigning existing members. `setup_demo` seeds separate accounts with protected input and uses the same client and assignment services as the UI. A repeat run preserves revocations. Invitations are outside this implementation. The client directory is a management view of names and grants. Managers still need their own explicit assignment to open a workspace.

### Permissions

| Action | Owner | Admin | Accountant | Client user |
| --- | --- | --- | --- | --- |
| See own practice and assigned links | Yes | Yes | Yes | Yes |
| Create clients, view directory, change grants | Own firm | Own firm | Deny | Deny |
| Queue or view a synthetic check | Own membership | Own membership | Deny | Deny |
| Open or switch client workspace | Assigned | Assigned | Assigned | Single assigned client |
| Upload and poll own status | Assigned | Assigned | Assigned | Own uploads only |
| Chat, own history and linked evidence | Assigned | Assigned | Assigned | Own chat and its citations only |
| Browse documents, find text, inspect, export or view page images | Assigned | Assigned | Assigned | Deny |
| View other job statuses and retry eligible failures | Assigned | Assigned | Assigned | Deny |

All cells require an active membership for the requested firm. An unassigned accountant sees an empty practice overview. Anonymous requests redirect to login. Revoked, mismatched and unassigned client requests return 404 without client metadata. A valid member without management rights gets 403 before a directory or roster lookup. Workers have no public session. The document worker verifies the persisted scope and live lease.

[Access policy](../app/desk/access.py) implements the allowlist. `client_scope` checks the requested action after fetching the client through `assigned_clients`. Unknown actions deny access. `ClientScope.children` filters staff queries by both parent IDs. Restricted users cannot call that general listing helper. Own-upload status checks the uploader. History and restricted citations resolve through the current user’s live assignment and saved turn.

The [workspace script](../app/desk/templates/workspace.js) keeps a request controller per panel. Switching cancels requests, clears the DOM and navigates to a new URL. Late responses must match the current controller even after body download. A page restored from history reloads. There is no session-wide client selection. Fetch timeouts are 20 s normally and 120 s for uploads. An accepted job can finish after the browser times out. Private views use no-store.

## Local extraction contract

`desk.extraction.extract(data, document_id, *, model_dir=None, preview=None)` accepts authorized bytes and an ID provided by the caller. It returns a validated JSON-compatible dictionary or raises `ExtractionError` with a short code for recognized input failures. It does no tenant lookup or persistence. The offline command supplies a run-local ordinal and hash prefix. The worker loads bytes through the authorized client and document, passes the real document UUID and binds all results to its staged revision. The schema version identifies a data format. Each publication has a separate revision and client index version.

| Key in `practicedesk.extraction/1` | Meaning |
| --- | --- |
| `schema`, `document_id`, `kind` | Version, caller ID and classification from headings and table content. |
| `pages[]` | Ordered 1-based pages with method `native`, `ocr` or `mixed`, transform, Unicode text and ordered blocks. A newline separates blocks. Spaces around a vertical bar separate cells. Each block has an ID, section number when detected, source anchor, method, confidence, review flag and cells. |
| `sections[]` | Printed number, heading title, block ID and anchor. Keep the numbered heading as context for subsequent blocks. |
| `tables[]` | Table ID, kind, ordered columns and header block IDs. Each row references its block and current header, with an anchor and named cells. Repeated headers resume compatible columns. A continuation can inherit the previous header. Repeated invoice IDs remain separate tax lines in page order. |
| `fields`, `taxes[]`, `adjustments[]` | Distinct seller, buyer, manufacturer and registrant evidence, GST identifiers, invoice or credit number, original reference, date, currency, subtotal, total and labelled components. An original reference is a printed identifier. There is no automatic foreign key to another invoice. |
| Observed values | `raw` preserves the source transcription. `value` holds the normalized string, such as an ISO date or decimal. A missing cell is null, a failed numeric parse has a null value and an observed zero is retained. `method` records native, Paddle, ink or Tesseract recognition. `confidence` is a model score or null for native data. It is not a calibrated probability. `review` flags uncertainty or disagreement. |
| `warnings[]` | Code, message and source anchor. An unresolved mark retains a box and null offsets without invented text. |
| `reconciliation` | For invoices and credits, save printed and computed totals, row sum, signed difference, tolerance, operand anchors and printed anchor. Use Decimal to sum signed amounts plus explicit taxes and adjustments, with discounts negative. Exclude page subtotals. A difference of `printed − computed` outside ±0.01 currency units is a mismatch. Missing amounts or final total give `incomplete` with no inferred difference. |

Each anchor has `document_id`, `page`, `box` and half-open `start`, `end` offsets in that page's text, counted in Unicode code points. A field may cite its enclosing line or cell. Boxes use top-left origin and normalized [left, top, right, bottom] on the original displayed page. `transform` records PDF rotation, render scale, source and aligned dimensions, counterclockwise orientation and deskew. Its six coefficients map aligned pixel corners to normalized source coordinates as `(a*x+b*y+c, d*x+e*y+f)`. For mixed crops use `aligned_to_crop` on all four corners, scale by crop size and add the source rectangle origin. Normalize by the page dimensions. The inspector scales the saved box to the source image and rotates both together. The initial viewer angle is the negative of `rotation_ccw`. Local crop enlargement and preprocessing stay inside the cited region.

Fewer than ten alphanumeric characters or excessive replacement glyphs trigger whole-page recognition. Otherwise images covering at least 2.5% of the page and at least 32 pixels on each side can add evidence outside native text boxes. The recognizer tries one alternate crop on difficult regions, an optional printed Tesseract read and one extra pass for print touching coloured ink. The costliest steps run locally and within the [document limits](../README.md#local-extraction). The worker bounds subprocess runtime.

`preview(page_number, image)` may write temporary source renderings while decoding. `schema.validate` checks document identity, page order, offsets, bounds, header and row links, numeric values, arithmetic and JSON serialization. The command writes the JSON and HTML to scratch space and renames the directory only on success. A failure such as `unreadable_document` leaves a manifest entry without a partial result. The private offline report has no HTTP route or user permissions. The HTTP export instead reads an authorized active revision.

[Extractor](../app/desk/extraction/__init__.py) · [Page routing](../app/desk/extraction/pages.py) · [Affine mapping](../app/desk/extraction/layout.py) · [Amounts](../app/desk/extraction/invoice.py) · [Validator](../app/desk/extraction/schema.py) · [Inspector](../app/desk/templates/inspector.js)

## Upload to search

```mermaid
sequenceDiagram
    actor U as User
    participant D as Django web
    participant P as PostgreSQL
    participant S as Private disk
    participant W as Worker
    U->>D: POST batch in firm and client
    D->>P: Resolve membership, assignment and action
    D->>S: Stream, hash and sync original
    D->>P: Lock member and client, recheck scope and digest
    alt Duplicate
        D->>S: Remove redundant copy
        D-->>U: Duplicate receipt subject to ownership
    else New bytes within quota
        D->>P: Commit document, job and first event
        D-->>U: 202 with stable IDs
        W->>P: Claim due job, commit lease
        W->>S: Verify digest, extract and render
        W->>P: Stage private revision and chunks
        U->>D: Ask while indexing
        D->>P: Rank authorized Ready data only
        D-->>U: Earlier evidence and pending count
        alt Transient index failure with budget
            W->>P: Record Failed, remove staged rows, set due time
            opt Staff requests early retry
                U->>D: POST retry
                D->>P: Reauthorize and requeue same job
            end
            W->>P: Reclaim when due with fresh token
            W->>S: Rebuild from original
            W->>P: Stage replacement revision
        else Permanent failure or exhausted attempts
            W->>P: Record Failed with no due time
        else Initial stage successful
            W->>P: Retain staged rows for validation
        end
        opt Complete attempt with live lease
            W->>P: Validate and commit Ready, revision and version
        end
    end
    U->>D: Ask again
    D->>P: Authorize, rank or reuse IDs, verify evidence and scope
    D-->>U: Claims with links or explicit absence
    U->>D: Open citation
    D->>P: Recheck grant and source
    D->>S: Read private PNG
    D-->>U: Staff page or restricted crop
```

### HTTP contract

[Document routes](../app/desk/documents.py) · [Chat routes](../app/desk/chat.py) · [Upload limits](../app/desk/uploads.py). Paths below extend `/firms/{firm_id}/clients/{client_id}/`. All require a current assignment. Times are ISO 8601 strings or null. Errors for scoped object lookups are 404, including a foreign firm/client pair. Role denials on an assigned workspace give 403.

| Method and path | Input | Response or behavior |
| --- | --- | --- |
| `POST uploads/` | Multipart `files` or `files[]` | 202 if any new job was queued, otherwise 200 with per-file outcomes. Each item has a position, IDs and state or error. Restricted duplicates owned by others return only position and duplicate flag. |
| `GET jobs/{job_id}/` | Scoped job | ID pair, stage, state, attempt, queue/start/finish times, error, retry time, revision and ordered event history. Restricted clients see only their own uploads. |
| `POST jobs/{job_id}/retry/` | Authorized transient failure | 202 with updated job status, same IDs and unchanged attempt count. Return 409 if exhausted, permanent or already running. |
| `GET documents/{id}/{revision}/extraction/` | Authorized Ready document | JSON object containing `revision` and `extraction`. Reject unknown, unready or mismatched versions with 404. |
| `POST search/` | Form field `q`, 1–180 characters | `hits` with up to 30 matching Ready blocks in revision and ordinal order with name, document ID, revision, page, section, passage, anchor and viewer URL. Staff only. |
| `POST chat/` | Form fields `question` (1–600 characters) and exactly one `document` (UUID or explicit `all`) | Claims, quotes, document/revision/page/section/block, box, parent context, link, server milliseconds, cache state and index version. A missing filter gets 400, unauthorized or unknown IDs get 404, an explicitly selected non-Ready file gets 409. |
| `GET conversations/` and `GET conversations/{turn}/` | Current assignment only | `items` with up to 20 recent questions, versions, timestamps and links or the saved answer with revalidated active sources. Answer version records its historical scope. |
| `GET conversations/{turn}/citations/{chunk}/` | Only an actual citation on this user's own turn | Return the corresponding crop from the private page after validating ownership, scope, active revision and quote. Staff can follow ordinary page links instead. |
| `GET documents/{id}/{revision}/pages/{n}/` | Optional `?block=` ID on that page | HTML with page rendering and transcription, 404 on an invalid page or block. Suffix `image/` streams its private PNG after the same authorization. Staff only. |

There is no raw original download route. [Size and time limits](../README.md#upload-and-search) apply before and after acceptance. A missing file list gives 400 `missing_files`. A declared upload over 102 MiB gives 413 `batch_limit`. Individual errors include `size_limit`, `unsupported_format`, `pdf_quota` and `image_quota`. A plausible signature may still fail decoding asynchronously.

### Worked requests

The following examples use shortened IDs in place of UUIDs and show selected JSON fields. Reproduce the invoice with the [XR-718 test](../app/desk/test_review.py). In a signed-in staff session send `POST uploads/` with repeated multipart `files` parts for the invoice, a damaged PDF with a valid prefix and an unsupported text file. The response is 202.

```json
{"files":[
  {"position":1,"created":true,"duplicate":false,"document_id":"D","job_id":"J","state":"queued","stage":"extract"},
  {"position":2,"created":true,"duplicate":false,"document_id":"E","job_id":"K","state":"queued","stage":"extract"},
  {"position":3,"error":"unsupported_format"}
]}
```

Poll `GET jobs/J/`. The response includes `job_id`, `document_id`, `state`, `stage`, `attempt`, `queued_at`, `started_at`, `finished_at`, `error`, `revision`, `retry_at` and ordered `history` entries with `at`, `attempt`, `state`, `stage` and `error`. The successful job ends `ready/index` with revision R. For `GET jobs/K/` and a subsequent `POST jobs/K/retry/` the failure and 409 response are respectively

```json
{"state":"failed","stage":"extract","attempt":1,"error":"unreadable_document","retry_at":null,"revision":null}
```

```json
{"error":"not_retryable"}
```

`GET documents/D/R/extraction/` returns the full [validated schema](#local-extraction-contract). This excerpt shows the seller's enclosing source line and the signed reconciliation.

```json
{"revision":"R","extraction":{
  "schema":"practicedesk.extraction/1","document_id":"D","kind":"invoice",
  "fields":{"seller":{"raw":"Aspen Fabrication","value":"Aspen Fabrication","method":"native","confidence":null,"review":false,
    "anchor":{"document_id":"D","page":1,"start":39,"end":65,"box":[0.037189,0.1888741,0.1959646,0.2079611]}}},
  "reconciliation":{"printed":"85.25","computed":"85.25","difference":"0.00","status":"balanced"}
}}
```

`POST chat/` with `document=all&question=Who+supplied+copper+spacers%3F` returns 200. The first citation in this excerpt uses `F` and `C` for the URL's firm and client UUIDs.

```json
{"document":"all","version":1,"cache":"MISS","pending":0,"ready":1,
 "claims":[{"text":"XR-718 · Copper spacers · Seller — Aspen Fabrication",
 "citations":[{"document":"D","revision":"R","page":1,"block":"p1b3",
 "quote":"Sold by: Aspen Fabrication","url":"/firms/F/clients/C/documents/D/R/pages/1/?block=p1b3"}]}]}
```

The full response also includes turn `id`, `created`, `question` and `elapsed_ms`. Each citation includes integer chunk `id`, `name`, `section`, `context` and `box`. Staff get an `extraction` link. Client users get a turn-specific crop URL instead of a staff page link. The crop uses the union of cited boxes with a small pixel margin clipped to the source PNG. Pending counts for this role cover own jobs only. A saved turn omits live timing, cache and counts. An unsupported question still returns 200 with an explicit no-answer claim. Invalid keyword input gives 400 `invalid_query`. A missing or repeated chat filter gives 400. Unknown or forbidden selections give 404.

### Claims, publication and restart

[Intake](../app/desk/uploads.py) · [Worker](../app/desk/jobs.py) · [Recovery tests](../app/desk/test_jobs.py)

The normal path is `queued/extract → processing/extract → processing/index → ready/index`. Failures retain their stage. A scheduled retry moves from `failed` directly to `processing/extract` when claimed. Manual retry first records `queued/extract`. The original queue timestamp stays fixed. Each event preserves the attempt number.

1. Stream to a generated UUID path while hashing. Flush and sync the bytes, then lock uploader membership and client, recheck assignment and check digest before quota. Commit document, job and first event together. Drop redundant temporary files. Changed bytes under the same name create a new document. Terminal failures release quota but retain their digest, job and original. After interruption `clean_uploads` checks live references again before removing orphaned files older than one hour.
2. Claim a due job with `SELECT … FOR UPDATE SKIP LOCKED` on the job and firm. Choose the least recently started eligible firm and allow one processing job per firm. Commit the 90-second lease and new attempt UUID before spawning the CPU renderer. Verify the original digest. Renew every 15 seconds while rendering, checking assignment. Terminate on a 45-second page stall or 300-second extraction limit. No database transaction spans OCR.
3. Validate the schema again in the parent. Enter the index stage, refresh the lease, stage a revision and write blocks in page-aligned batches targeting 200 rows. Check a 60-second staging budget at batch boundaries. Each write locks and matches the current unexpired token. In one transaction compare stored passages, sections, pages and anchors with every expected block, verify nonempty previews, reauthorize, recheck the lease, set Ready with the matching revision and increment the client version once.
4. Record Failed, timestamp, stage and a safe code. Remove the unpublished revision and chunks. Permanent errors stop. Transient failures and expired leases permit three claims total with 10 and 60 seconds of backoff. An eligible manual retry starts sooner with the remaining budget. Each attempt rebuilds from original bytes under a fresh UUID. Expired owners cannot write, fail or publish the replacement. Duplicate submissions never reset the budget.
5. PostgreSQL and the private volume persist across native restarts. The polling worker reclaims abandoned jobs after lease expiry. Back up the database and volume together. Disk loss requires restoration.

### Search correctness and reuse

Resolve the authenticated member, firm, assigned client and role on every request. An explicitly selected document must belong to this client. For a restricted user, individual selections are limited to their own uploads. All Ready chat can use every published document in the assigned client, with only supporting crops available to restricted users. An empty scope returns an empty evidence set.

1. [Passage builder](../app/desk/passages.py) enriches the existing chunks without changing IDs. Migration 0004 backfills prior revisions. Group adjacent prose within a page and heading up to five lines and 560 characters, preserving the block IDs. Keep table headers with rows and the field role with the original value. Index normalized terms with a PostgreSQL GIN expression.
2. [Ranking](../app/desk/retrieval.py) uses a union of normalized query terms and relevant structural terms over active, in-scope chunks. Consider at most 500 candidates by PostgreSQL text rank. Weight rarer terms by inverse frequency, favor descriptions and body text over headings, boost roles, durations and override language, penalize repetitions and diversify product rows. Keep up to 100 ordered IDs. A high lexical score is a lead and still requires supporting facts.
3. [Answer assembly](../app/desk/answers.py) resolves labels within a revision. Join a manufacturer's name to a separate legal registrant only on exact normalized name equality. Never substitute a seller identifier or trade name. Compare qualifying time periods and explicit precedence references. Report conflicting durations when precedence is unclear. Use an extractive fallback for specific matches and abstain on unsupported parts.
4. [Citation validation](../app/desk/chat.py) re-fetches cited chunks through the scoped Ready query. Select only the cited JSON pages. Check document, page, block, bounding box, character slice and field text before exposing evidence. Staff links identify the first highlighted source block. Restricted links crop the cited lines. Source text and questions are rendered as text. No remote model, whole-document prompt or generative fallback is used.

Django's local memory cache stores ordered chunk IDs, including empty lists, for at most 120 seconds and 256 entries per process. The SHA-256 key binds user, membership, assignment ID, role, firm, client, explicit file or all, normalized query, client publication version and lexical/model configuration version (`lexical-2/local-extractive-2`). Bump this constant when ranking or answer rules change. Questions are independent, with no implicit conversational input. Only ranking is reused. Each answer shows HIT or MISS and total server time including validation. A different replica or restart may incur a cold miss.

Read the assignment and current version before lookup. Re-fetch IDs through authorized Ready revisions. After ranking, lock membership and client in publication order and re-read the grant, role, version and active document/revision pairs. Reject an access change. On publication changes discard the computation and retry with the new scope, up to three passes, then return 409. Save the turn and populate the cache only after verification. No cache entry can grant access. History shows its original version and is separate from live queries.

## Hosted storage

[Hosted startup](../app/hosted.py) checks the private documents bucket and migrates the isolated practicedesk schema through a TLS Session pooler connection. The [storage adapter](../app/desk/storage.py) keeps the same client, document and revision UUIDs. Original and page writes go through the server before acceptance and activation respectively. Downloads still pass through Django role, assignment and object checks. A worker downloads and verifies the original, renews its lease between preview uploads and removes the attempt scratch directory. A storage outage during intake returns a per-file error. During processing it consumes the normal retry budget. Unreferenced cloud files can outlive a failed attempt. See [deployment limits](../DEPLOY.md).
