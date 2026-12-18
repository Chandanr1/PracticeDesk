# Practice Desk evaluation

18 December 2026 · Native Windows, CPU only. [Setup](README.md#native-windows-quickstart) includes the local PostgreSQL instance and pinned OCR assets. Run from the repository root with the native stack running. No API key, supplied documents or demo account is needed for the first suite.

| Final local run | Passed | Failed | Skipped |
| --- | ---: | ---: | ---: |
| Django tests, 163.343 s | 58 | 0 | 0 |
| ZIP comparison groups | 101 | 0 | 0 |
| Private Chrome scenarios | 8 | 0 | 0 |

Keep these units separate. The initial ZIP run had 97 passing groups and two failures. The rerun retained those comparisons and added two warm repeats. The damaged PDF's failure is expected. Of 15 submissions, 14 published 48 pages and one failed at extraction. These results cover the measured inputs only.

## Reproduce the invariants

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py app\verify.py
function Invoke-PracticeCase([string]$Test) {
    & $py app\manage.py test "desk.$Test" --noinput -v 2
}
```

Use one test command at a time. Django creates and drops a test database. [Original synthetic documents](app/desk/test_review.py) are built in memory with a small [PDF writer](app/desk/test_chat.py). [Scans](app/desk/test_extraction.py) are generated with Pillow. The same request handlers, PostgreSQL constraints and worker processing functions run in the integration tests. The worker launches its normal extraction subprocess.

| Input | Exact PowerShell step | Expected | Observed | Result and notes |
| --- | --- | --- | --- | --- |
| New signup, new client, reordered GBP invoice with instruction-like text | `Invoke-PracticeCase test_review.ReviewTests.test_new_owner_new_layout_and_inert_instructions` | 4 × 20 + 8 VAT − 2.75 discount = 85.25. Null unit, zero price. Vendor supported. Script inert. | Two rows, 85.25, difference 0.00. Missing unit distinct from 0.00. Aspen Fabrication cited. Escaped script. Unrelated question unanswered. | PASS |
| Identical bytes renamed, then changed vendor and total under original filename | `Invoke-PracticeCase test_review.ReviewTests.test_renamed_duplicate_changed_vendor_and_total` | Reuse ID, then create a new one. Second difference +2.00. | Two documents, jobs and revisions. Scoped Oriole Forge result, 87.25 printed vs 85.25 computed. | PASS |
| Copper spacers, absent ceramic mugs and absent copper wire | `Invoke-PracticeCase test_review.ReviewTests.test_qualifiers_and_repeated_verbs` | Answer only for spacers. Explicitly withhold both other suppliers. | Aspen Fabrication and a missing part. No wire supplier. | PASS after fix. Repeated verbs dropped the second product and partial overlap lost qualifiers. |
| Porcelain exception on page 2, then contradictory rider | `Invoke-PracticeCase test_review.ReviewTests.test_exception_and_separate_unresolved_rule` | 48 hours replaces 21 days. New 72-hour rule must remain unresolved. | Pages 2 and 1 cited. Warm HIT became MISS and both documents appeared in the conflict. | PASS |
| Notice without a time limit, then new six-day claim rule | `Invoke-PracticeCase test_chat.ChatTests.test_unknown_scope_never_broadens_and_cached_absence_expires_on_publish` | MISS, HIT, still absent while pending, MISS on publication. Invalid ID cannot widen scope. | Six days after one version increment. Invalid, duplicate and foreign filters rejected. | PASS. Ranking was deliberately forbidden on the warm call. |
| Duplicate race and two contenders for PDF slot 50 | `Invoke-PracticeCase test_jobs.QueueTests.test_concurrent_duplicates_quota_and_orphans` | One new ID for identical bytes. Only one last slot. Duplicate at quota still allowed. | 50 documents and jobs. One quota rejection. Other client accepted the same bytes. | PASS |
| Worker killed after claiming a job | `Invoke-PracticeCase test_jobs.QueueTests.test_worker_process_exits_after_committing_claim` | No takeover before expiry. A second token can publish once. | Child exited 42. Attempt 2 Ready with one chunk. | PASS. Test advances stored lease and due times. |
| Real partial index write followed by an injected failure | `Invoke-PracticeCase test_jobs.QueueTests.test_partial_write_concurrent_visibility_retry` | Partial data invisible. Both firms keep old results. Retry publishes once. | Failed at index. Three documents, three jobs, four active chunks after retry. One new revision. | PASS. Test-only barrier and fault after one chunk. |
| Staff, unassigned, foreign, new signup and restricted sessions after removing grants | `Invoke-PracticeCase test_review.ReviewTests.test_direct_links_after_revoke_and_in_unrelated_sessions` | No read, write, chat, upload, retry, export or evidence access. | 12 actions × 5 sessions returned 404. No extra job, document or surviving turn. | PASS. Previously warm chat included. |
| Rotated JPEG and PNG | `Invoke-PracticeCase test_jobs.QueueTests.test_real_image_worker_and_rotated_ocr` | Both formats pass the actual worker and retain page evidence. | Both Ready. | PASS |

**Test doubles.** The punctuation guard uses a mock second OCR result. Other tests inject a database write failure, health probe failure, expired time, shorter limits, index failures or a race at a specific boundary. These exercise error handling. They do not measure natural failure rates. The supplied-document run below uses real OCR and real workers without injected answers, faults or clock changes.

## Reproduce the supplied-document run

Use the unmodified candidate fixtures ZIP or a directory containing its extracted files. These fictional files are intentionally excluded from Git. Run the following once in PowerShell after the setup above.

```powershell
$source = Read-Host 'Path to the fixture ZIP or folder'
& $py evaluation\fixtures.py $source
```

[Runner](evaluation/fixtures.py) reads only the 15 named inputs, never extracts ZIP paths and rejects duplicate or missing names. [Expected values](evaluation/expected.py) are test-only. The runner uses four isolated workspaces in two practices, separate sessions, a random disposable PostgreSQL database, temporary private storage and a fresh worker process per claim. Open the printed JSON filename under `artifacts/evaluation/` for per-check counts, failed sample positions, states, timings and citation locations. A failed comparison exits nonzero. A stopped run or incomplete report is not a pass.

**Measurement method.** Counts are exact comparisons on this corpus. For 83 native SKU rows and 173 tax lines, the reference is each original PDF text line and page read directly with PDFium, independent of the application's row grouping but sharing its decoder. The other 30 invoice rows use manually checked values. The two partial copies are scored separately. Citation checks require the expected claim and set of document/page pairs, a matching quote and block in the authorized transcription, and a successful page request. Repeated references count each time. A wrong or missing claim fails its question even if there are no citations to count.

### Observations from the supplied ZIP

The run started at 00:45 IST on 18 December 2026 using CPython 3.13.1, Django 5.2.20 and PostgreSQL 17.12. Each step below is a check within the single ZIP command above. Inspect the named check or query in its report. The same reader returned identical bytes for all 15 files from the extracted directory.

| Input | Step in ZIP run | Expected | Observed | Result and notes |
| --- | --- | --- | --- | --- |
| Damaged PDF plus JT-2026-014 | Check `damaged input isolated` and `text totals` | One permanent extraction failure. Valid invoice adds 300 handling to 11,590. | Failed/extract with no revision. Valid file Ready at 11,890.00 and difference 0.00. | PASS. The damaged file is the negative control. |
| Seven complete invoices or credits and one registration | Check `complete invoice and credit rows`, `header values`, `header locations` | 113 rows, 48 sampled values and 48 source pages | 113/113 rows, 48/48 values, 48/48 field locations | PASS. Field locations include multiple fields on the same page. |
| PNG QP-2026-031 and two-page CT-205 | Check `scan totals`, `timber totals`, `adjustments and tax` | Printed minus computed = +10 and +75. No unprinted freight adjustment. | 3,250 − 3,240 = 10. Timber 273,877.48 − (232,036 + 41,766.48) = 75. Both flagged. | PASS |
| Partial timber PNG and rotated JPEG | Check `rotation`, both `normalized rows` and `incomplete copy` checks | 16 rows each. No final total. Different orientations. | 16/16 each, totals absent, 0° and 270° corrections | PASS |
| Signed credit CN-RM-071 and seven-page register | Check `credit totals`, `register exact lines`, `register breaks`, signs and headers | −2,102.76 referencing RM-071. Preserve all lines, including repeated invoice IDs. | 173/173 lines, 12/12 break neighbours, seven headers, 21 negative gross amounts, 20 amendments. Reference and total matched. | PASS |
| Mixed packet and ink samples | Check `mixed log`, `ink notes`, `unreadable ink` | Digital cover, OCR log, two selected log rows, seven notes including variants and two unresolved marks | 14 log rows. Four temperature loggers under review with one file missing. Cartons logged 09:52. 7/7 notes and 2/2 marks. | PASS. Copies are correlated observations. |
| Small footer and print intersecting handwriting | Check `small registration footer` and `overlapping printed punctuation` | Complete page count and exact punctuation | Footer 1/1 and overlap 3/3, initially 0/1 and 1/3 | PASS after fix. Muted print had been erased as pen ink. Punctuation under ink now gets a bounded second read for long nonnumeric prose, accepted only with word agreement. |
| Juniper composite supplier question and paraphrase | Inspect J and J2 | Separate steel, timber and footwear sellers plus timber GSTIN | Northforge, Cedarline and Dockstep on their respective first pages. Timber ID 05DEMOX0205T1ZX. | PASS |
| Meridian steel bill before and after registration, then bill only | Inspect M and M2 | Rivetlane sells, Arcbeam makes. Withhold manufacturer ID without explicit registration. | Manufacturer ID absent, then 05DEMOX0105A1ZX from separate p1 registration, absent again under the bill filter. | PASS |
| Cedar notice, agreement, paraphrase and unrelated question | Inspect C, C2 and missing | No notice deadline. Specific 14-day rule overrides standard 30 days. No insurer ID. | Notice abstention, then §13.2 p13 and §1.2 p1 with notice p1. Unrelated question had no citations. 120/120 subsection locations. | PASS |
| Cedar and Juniper during live timber OCR | Check `two firms during real OCR` and `citation pages and verified links` | Query Ready material in both firms while processing. Match each source to a supported assertion. | Job still processing after both queries. Across 21 requests, 53/53 expected claim fragments and 102/102 cited occurrences matched. | PASS. The count includes repeat calls and multiple links for one claim. |

### Local timings and reuse

| Measured interval | Sample size | Median | Range |
| --- | ---: | ---: | ---: |
| Multipart POST to response, in-process Django client | 11 requests | 77.06 ms | 64.66–211.41 ms |
| Queued to terminal state, including process startup and batch waiting | 15 jobs | 7,645.30 ms | 3,750.34–53,735.82 ms |
| Started to terminal state, including the expected failure | 15 jobs | 3,636.37 ms | 1,018.70–35,271.51 ms |
| Chat server time on ranking MISS | 17 calls | 144.23 ms | 79.45–314.15 ms |
| Chat server time on ranking HIT | 4 calls | 85.41 ms | 67.57–108.02 ms |

Immediately repeated MISS → HIT pairs in milliseconds were 154.81 → 67.57 for the notice alone, 207.07 → 108.02 after agreement publication, 151.13 → 89.50 for Juniper and 129.85 → 81.32 for Meridian. The remaining misses cover different questions and filters. These measurements include authorization and answer assembly. They exclude browser rendering and external network time. Worker processes in this harness start separately for each claim. These local results do not establish a production SLA.

The page extractor prefers native geometry and invokes local OCR for weak text or images. A claim owns a lease. Staged data stays hidden until the worker publishes the complete revision and advances the client index version in one transaction. Ranking uses weighted lexical evidence and clause context. Only ranked IDs are reused. Access is rechecked, and the key includes the user, assignment and role, firm, client, document scope, normalized question, published version and retrieval version. The process-local cache holds at most 256 lists for 120 seconds. The notice-only HIT on version 1 became a MISS on version 2, and returning to a notice-only filter also missed.

## Restart and browser checks

The existing demo is a separate population from the ZIP test. With no new uploads in progress, stop the native launcher with `& $py scripts\windows.py stop`, wait for the original terminal to report shutdown, then run `& $py scripts\windows.py start`. Reopen an existing job's history and source page and compare their IDs and contents. The local snapshot before and after the restart matched for 16 documents and jobs, 15 Ready revisions, one expected failure, 49 page images and 1,645 active chunks. The comparison included original and image hashes and index versions. Existing Ready extractions are preserved. The corrected OCR measurements come from fresh ingestion in the disposable database.

In Chrome, open a client as an accountant assigned to two clients. Ask about a stocked item. Switch clients before the response arrives, then return with Back. The second client should have an empty draft and no prior client's results. Playwright held real responses to make the timing deterministic. The old workspace disappeared before the destination arrived. The next question returned the second client's supplier. Eight browser scenarios passed, including a restricted crop, a foreign 404 and a timeout followed by a successful retry. The local harness uses protected demo logins. It and the screenshots are excluded from the clean-clone suite.

## Limits and next fix

The supplied packet was used for diagnosis and reruns. These numbers measure regressions on known samples. They cannot estimate accuracy on all invoices, handwriting or legal wording. Unusual labels, faint ink and multi-column scans still need visual review. The lexical answer rules may abstain on unfamiliar wording. The next improvement would be a separate held-out set of weak scans with independently marked boxes and amounts, followed by measuring how often uncertain values escape review.

**Release checks pending.** Docker runtime, a clean release checkout, hosted worker and storage persistence, public HTTPS reachability, public revision and submission remain unverified. A persistent, authorized zero-cost deployment target is still needed.

## Hosted adapter regression

On 18 December 2026 the Windows verification command passed 61 tests with zero failures and skips, including three [additional storage tests](app/desk/test_storage.py). Reproduce with the native stack running using `.\.venv\Scripts\python.exe app\manage.py test desk.test_storage --noinput`. Actual PostgreSQL, worker processing and Django requests used a simulated Storage transport. The tests verified private page and crop access after local files disappeared, foreign and unassigned denial before any remote read, duplicate cleanup, failed upload and processing on outage, and public bucket rejection. Live provider verification is separate.
