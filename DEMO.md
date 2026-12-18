# Practice Desk in five minutes

[Setup](README.md#try-the-two-practices) · [Measured results](EVALUATION.md) · [Access rules](LLD/README.md#permissions)

## Before the clock starts

Use a fresh local demo with the approved synthetic packet. Seeding creates accounts and grants only. Keep the packet and all login details private. For hosted review, use the temporary accounts in the private submission and only documents approved for that environment.

Open independent browser profiles for `juniper`, `meridian`, `cedar`, `unassigned` and `owner_a`. These are role selectors for the [local helper](README.md#try-the-two-practices). Tabs within one profile share cookies. Prepare these files through **Upload files** and wait for Ready.

| Profile | Workspace | Prepare before the demonstration |
| --- | --- | --- |
| `juniper` | Firm A · Juniper Transit | Steel NST-441 and footwear DS-119. Reserve the two-page CT-205 timber scan for the live upload. |
| `meridian` | Firm A · Meridian Venue Works | Distributor bill RM-071 and the separate manufacturer registration scan. |
| `cedar` | Firm B · Cedar Fulfilment | Service notice and 24-page agreement. |
| `owner_a` | Firm A · create a new **Upload checks** workspace via **Manage clients** | Leave empty. The recovery examples belong here, separate from the three client folders. |
| `unassigned` | Firm A · practice overview | Confirm no assigned clients. |

Open [the evaluation table](EVALUATION.md#reproduce-the-invariants) in another tab. A repeated upload reuses the same job. For another live run use fresh workspaces with the corresponding assignments or a separate clean local installation. Renaming alone cannot restart OCR.

## 0:00–0:50 · Keep searching during OCR

In Juniper choose **Ask documents → All Ready documents**. Ask “Who supplied our steel stock, timber and safety shoes? What GSTIN is listed for the timber supplier?” Timber should lack support. Note the index version.

Start **Upload files** with CT-205. When **Processing** appears, immediately ask “Who supplied our steel?” in Juniper and “How long do we have to file a claim for late refrigerated cargo?” in Cedar. Check Northforge and the 14-day rule while Firm A still processes the scan. Keep Juniper's queue visible in a second tab in that profile. If processing has already ended, use the [measured overlap case](EVALUATION.md#observations-from-the-supplied-zip) and label the live overlap unobserved.

## 0:50–1:45 · Compare two firms and two clients

Ask “Who supplied our steel?” in Meridian. The answer is Rivetlane Metals Distribution. Compare Juniper's Northforge Steelworks. Open each seller citation. In Meridian ask “Who supplied our steel, who manufactured it, and what GSTIN belongs to the manufacturer?” Show Arcbeam on the bill and follow the registration evidence under **More evidence**. Select just the bill and repeat to see the unsupported identifier withheld.

Copy the Juniper workspace address and use **Copy link address** on its steel citation. Open both URLs as `unassigned` and again as `cedar`. Expect four 404 pages. Keep each session signed in so a login redirect cannot masquerade as denial.

## 1:45–2:45 · Prove publication and recovery

In **Upload checks** submit the recovery folder's selectable JT-2026-014, scanned QP-2026-031 PNG and damaged PDF together. Leave this queue running.

Return to Juniper. After CT-205 is Ready repeat the full opening question. A newer version and fresh ranking now include Cedarline Timber Company, its GSTIN and the original two sellers. Repeat immediately to see a HIT in the same web process. Change the file filter to get a different key. Upload the same scan with a different filename. Check **Already submitted**, one timber document, the same job ID and no additional search result or version increment.

## 2:45–3:35 · Inspect extraction and failure

In **Upload checks**, choose **Details → Job history** on the damaged file. It failed at extraction with no published revision. Both valid neighbours should finish. Open **Rows** on the text invoice and **Overview** for 11,590 plus 300 handling, printed and computed 11,890. Open the scan. Printed 3,250 minus computed 3,240 gives +10. Select **Text** for “Recheck freight” and **Review** to highlight the unresolved mark on page 1. **Open JSON** exposes the anchors. The unreadable PDF needs corrected bytes. A transient indexing error has a separate [retry test](EVALUATION.md#reproduce-the-invariants).

## 3:35–4:25 · Find the exception and abstain

In Cedar ask “What is the claim deadline for a delayed temperature-controlled shipment? Does the service notice state a different deadline, or does the agreement supply it?” Open §13.2 on page 13. The 14 calendar days run from the scheduled delivery date. Compare §1.2 on page 1, the general 30-day rule. The notice supplies no replacement deadline. Select the notice alone and repeat. Finally ask “What is the insurer's policy number?” Expect “Not found in the indexed documents” and no invented citation.

## 4:25–5:00 · Show the checks

Point to the [six reproducible examples and more](EVALUATION.md#reproduce-the-invariants). Highlight the reordered invoice, rotated OCR, changed bytes, warm negative result invalidated by publication, interrupted worker and partial-index retry. Show the [measured timings](EVALUATION.md#local-timings-and-reuse). The cache holds ranked IDs for up to 120 seconds. A new index version changes the key immediately. End with a limitation from the [review notes](EVALUATION.md#limits-and-next-fix). Faint ink can still require human inspection.
