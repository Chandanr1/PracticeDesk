# Practice Desk · High-level design

**Running prototype** · One Windows host, one Waitress process, one persistent Django worker, PostgreSQL 17 and private disk. [Run it](../README.md#native-windows-quickstart) · [Inspect the contracts](../LLD/README.md) · [Review the measurements](../EVALUATION.md). The capacity model below is a proposal. No public deployment has been verified.

## One application, two processes

Both processes use the same code and dependency lock. Only Django web accepts browser traffic. The local listener uses loopback HTTP. Public deployment would add a trusted HTTPS proxy. The following boundary is logical. Firms share tables, CPU and disk.

```mermaid
flowchart TB
  U["Browser"] --> G["Django session and CSRF"]
  G --> F["Check active firm membership"]
  F --> C["Check client assignment and action"]
  F & C -. denied .-> X["Stop"]
  subgraph Scope["Active firm + assigned client"]
    C --> Q["Chat and ranked search"]
    C --> V["Inspect and open citations"]
    C --> A["Upload and status"]
    Q -->|Ready revisions| P[("PostgreSQL")]
    Q -->|Scoped ranked IDs| K["Web memory cache"]
    V -->|Check anchor| P
    V -->|Read page| S[("Private volume")]
    A -->|Queue job| P
    A -->|Save original| S
    P -->|Claim job| W["Persistent Django worker"]
    S <-->|Originals and previews| W
    W --> E["Page extraction and local OCR"]
    E --> I["Build and validate index"]
    I -->|Ready + version| P
  end
  classDef store fill:#e4f5f0,stroke:#24735f,color:#143f34
  classDef action fill:#edf3ff,stroke:#39588b,color:#172e57
  class P,S store
  class G,W action
```

## How a document becomes evidence

1. [Access](../app/desk/access.py) starts with an authenticated user and active practice membership. Client actions also require the exact assignment and role permission. Managers can change grants within their firm. Even they need a grant to inspect a document. Switching clients discards the current view. Each browser tab supplies its own URL.
2. [Upload](../app/desk/uploads.py) streams the original to a private UUID key and hashes it. Under a client lock it checks for an existing digest before quota, then commits the document and queued job together. The browser receives stable IDs and polls. A worker derives scope from the document and rechecks the uploader.
3. [Processing](../app/desk/jobs.py) claims a lease, launches a bounded child process and reads the original from disk. PDFium supplies native text and geometry. Weak pages and embedded scans use local CPU OCR. The worker validates the extraction and stages JSON, page images and indexed passages under a fresh revision. Only a complete revision becomes Ready. Its activation and the client's version increment commit together.
4. [Chat](../app/desk/chat.py) authorizes before ranking or cache reuse. It searches Ready revisions, rechecks scope and version, validates quotes and saves the turn against the assignment. A citation opens an authorized original page for staff or a supporting crop for the restricted user. No external inference or answering service is on this path.

### Limits and outages today

- The [polling worker](../app/desk/management/commands/worker.py) processes a health check and a document sequentially when both are available. Idle polls are one second apart. Each worker handles one document at a time. Row locks and skip-locked claims prefer the least recently served eligible firm, then its earliest due job. One processing document per firm limits contention. A single slow job still delays other firms on a single worker.
- OCR runs outside database transactions. Numeric library threads are bounded in the renderer. A 45 s stall in page output or 300 s extraction timeout kills the child. Index staging checks a 60 s budget between batches. The worker sets a 30 s SQL statement timeout. Missing OCR assets, child crashes and storage errors can retry twice. Invalid inputs stop. Only active revisions are searched throughout recovery. [Lease and failure details](../LLD/README.md#claims-publication-and-restart).
- PostgreSQL loss prevents authentication, upload acceptance and search. Web health returns 503 on database failure. The worker reconnects after 3 s on a polling database error. After a crash an expired 90 s lease permits recovery. Disk loss can leave searchable text without previews. Restore database and private bytes from a consistent backup before resuming service. Cached rankings disappear on process restart.

## Capacity plan for thousands of accountants

**Measured locally** · The [15-job run](../EVALUATION.md#local-timings-and-reuse) had a median processing interval of 3.64 s and a maximum of 35.27 s. It included native pages, scans and an expected failure. Median server times were 144.23 ms for 17 cold calls and 85.41 ms for four warm calls. This small run gives neither production p95 nor sustained throughput.

**Assumed busy hour** · 5,000 accountants in 500 firms. Assume 10% active, or 500 people. One question per active person per 50 s gives 10 queries/s. Size for a threefold burst of 30 queries/s. Assume 600 files/h (10/min), six pages/file and 25% scanned. That gives 3,600 pages/h, split between 900 OCR and 2,700 native pages/h. At 2 MiB/file, originals alone grow by 1.17 GiB per busy hour.

| Proposed work class | Assumed service time including overhead | Slots at full utilization | Initial capacity |
| --- | --- | --- | --- |
| Scanned pages | 20 slot-seconds/page, 180 pages/h per slot | 900 × 20 / 3,600 = 5 | 8 slots, 1,440 pages/h, 62.5% busy |
| Native pages | 1 slot-second/page, 3,600 pages/h per slot | 2,700 / 3,600 = 0.75 | 2 slots, 7,200 pages/h, 37.5% busy |

A slot processes one page at a time on provisioned CPU and memory. At a target of at most 70% utilization, round 5 / 0.70 up to eight OCR slots. That leaves **540 OCR pages/h** above sustained arrivals. An outage of 30 minutes adds 450 scanned pages. With new arrivals continuing, drain time is 450 / 540 h = **50 minutes** after recovery. A twofold inflow sustained for ten minutes instead adds (1,800 − 1,440) / 6 = 60 scanned pages and drains in about 6.7 minutes. These estimates assume enough eligible firms, no retries and adequate I/O. Benchmark mixed files and skewed queues before sizing. A backlog from one firm drains more slowly under a per-firm cap.

### Proposed production controls

- Scale web replicas against request concurrency and query latency, with pooled PostgreSQL connections and a 2 s search statement budget. Scale native parsing and OCR separately against estimated page work. Add page checkpoints, then validate and publish once per document. Keep one busy slot per firm while others wait, rotate firms between pages and allow at most two per firm on spare capacity. Reserve CPU for web and cap each renderer's memory after profiling.
- Measure waiting jobs, pages, oldest due age and arrivals minus completions by firm and globally. Alert if oldest wait exceeds 120 s for five minutes, or depth exceeds 50 waiting files for five minutes. Check lease expiries, stage errors, worker heartbeat and firm skew. Replace a dead worker, repair model assets or add CPU according to the cause. Pause OCR dispatch during a widespread dependency failure so retries are preserved. Continue native work and serve prior Ready evidence when storage and SQL are healthy.
- Alert on server-side chat p95 above 1 s for five minutes. Inspect candidate counts, GIN plans, lock waits, connection use and HIT rate before adding web capacity. Page on database unavailability or disk below 15% free. Export counts and timings without names, questions, document text or credentials. Test restore of private files and matching database snapshots. These dashboards, alerts, pool splits and backups are operational proposals.

## Two trade-offs

1. **Shared PostgreSQL.** Transactional claims, full-text indexes and atomic publication keep infrastructure and synchronization costs low. Large JSON and GIN writes compete with search, and lexical ranking misses some paraphrases. Separate search only if measured latency or recall warrants a second index and version synchronization.
2. **Private disk and CPU OCR.** One volume avoids network transfers and paid inference. Disk failure affects both processes and scans consume CPU. Track tenant bytes including derived images and backups. Before adding hosts, move immutable objects to private shared storage with scoped reads and lifecycle rules for abandoned attempts. Budget for I/O, replicas and retained backups as well as compute.

## Portable deployment at zero hosting spend

[Render Free with Supabase](../DEPLOY.md) runs web and worker in one container while awake. Both connect to the PostgreSQL Session pooler and a private Storage bucket. Scratch files are disposable. The service can sleep, so live verification and availability remain open. For continuous processing prefer an authorized always-on Linux host with persistent disk, SSH access and a stable HTTPS hostname. Use [supervised processes](../README.md#native-linux-option-proposed) or [Compose](../compose.yaml). Keep PostgreSQL and both file stores private. No provider or payment method is required locally.

A fallback is an approved continuously powered machine with an authorized persistent HTTPS tunnel. It requires operator sign-in, a stable address, proxy header checks and reboot recovery. A tunnel cannot keep a sleeping machine or worker alive. Reject any offer requiring spend, expiring storage or a sleeping worker. No host capacity or tunnel has been confirmed.

Before release, verify secure sessions, real uploads, worker OCR, access denials and new searches externally. Restart and verify persisted files, database state and fresh work. Keep the deployed revision and public source accessible through review.
