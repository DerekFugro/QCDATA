# QCDATA - next changes (from the Batch007 review)

Written 2026-12-04 for QCDATA's agent, from what Batch007 (Oct 18 - Nov 5, Richland26 SW1 buggy) taught us.
Goal: the crew runs QCDATA on the buggy at the end of each day and gets a short list of
**sections to re-collect before they leave the area**. Every problem below was found only after
days of processing; QCDATA should catch it the same evening.

Read `CONTEXT.md` and `Specs/QCDATA_Instructions.md` first. All the usual rules still apply:
read only, add-only report folder, plain English (grade 9), tests for every change, commit only when Derek says.

## Step 0 - make sure this is the newest code

The QCDATA reports from Nov 2026 were made by **rev 20261030-1815_10+changes** and use checks
**C18** (a laser starts or stops late) and **C19** (photo gaps at the start, middle or end of a run).
This folder's last commit is Oct 28 and has only C1-C17.

1. `git fetch --all` and compare `origin/main` and the `qcdata2` remote with this folder.
2. If C18 and C19 exist somewhere newer, tell Derek where, and wait before merging.
3. If they don't exist anywhere, add them as part of this work (the Nov reports show what they report).
4. Number the new checks below after the highest existing one (C20 onward if C18/C19 exist).

## New checks

### A. SBG files full of zeros
For every SBG raw session (`SBGData\<YYMMDD>\<session>\*.000, .001 ...` and its `.json`) and every
DataLogger file (`eventOutA.txt`, `utcTime.txt`, `nav.txt`, `diag.txt`):
- a file that is **all zeros** -> PROBLEM FOUND
- a file that is real data and then **turns to zeros** -> PROBLEM FOUND; say where (MB and the time
  of the last good record) and which runs fall in the lost time
- read every byte (about 1 GB a day); report how long it took

Batch007 examples:
- Oct 19, session 20261019.141047: `.000` is real data to 33.0 MB, then zeros (18:38:40 - 19:00 UTC lost).
- Oct 19, sessions 20261019.161126 and 20261019.171552: every file, the `.json` too, all zeros.
- Oct 19, DataLogger folders 161636, 172157, 172543: all zeros; run 143030 `diag.txt` all zeros.

### B. An SBG recording covers every run
For every C/V run: its time (from `utcTime.txt`, first to last record) must fall inside a raw SBG
session's recorded time. Also flag: empty session folders, and a missing hourly file (`.000`, `.002`
present but `.001` missing).
- a run with no SBG recording for its time -> PROBLEM FOUND (the run gets no GPS; it cannot be fixed later)

Batch007 examples:
- Oct 20: 14 runs (142411 - 155552) with no SBG recording; session folders 141912 and 151906 were empty.
- Oct 22: run 171153 starts after session 161939 ends (21:03:42 UTC).

### C. A session that holds both C and X sections
One session (one `FILENAME`) can have several Daily rows, one per section. Group the Daily by session:
- if some rows are C and some X -> NEEDS A LOOK, list the sections of each kind
- **check the session normally**: it is only "not checked" when **all** of its rows are X

Why: the processing dropped the whole session when one section was X, and 8 good sections were never
processed (Batch007: 20261030.111135, 20261103.113641, 20261103.145751, 20261103.152704).
34 more sessions from Nov 7 - 24 have the same mix.

### D. ACS version
Add `expected_acs_version` to `config.yaml` (now `2.6.5.774`). Read the version from the Daily
(`ACS Version ...` line at the end) and the status messages.
- different from expected -> NEEDS A LOOK; missing -> note

## Report: section first

We are paid by section, so the report leads with sections:
1. **Top: sections to re-collect** (red), with the session, the reason in plain words, and the km.
2. Then sections that need a look (yellow), then a count of sections that are fine (green).
3. Sessions with no section (logger only, false starts, not in the Daily) are listed at the end as
   **"sessions with no section"**, not as problems.
Keep the existing technical detail below that.

## Phase 5: the window for the crew

Finish Phase 5 so the crew can pick the drive and the day, press one button, and see the
section list. It must run on the buggy's PC. Target: one day checked in about 1-2 minutes.

## Test on Batch007

Use real data where we already know the answer:
- `F:\001_BuggyData\Buggy Issues\Batch007\5_Data_copies\SBGIssue\` - the Oct 19, 20 and 22 SBG sessions above
- the full Batch007 collection on the VM (`C:\Processing\Buggy\Batch007`), read only

QCDATA must find, at least:

| Day | What | Sections |
|---|---|---|
| Oct 19 | SBG zeros, runs 141538 - 144933 have no GPS | 301630, 301640, 301650, 301660, 301670 |
| Oct 20 | No SBG recording for 14 runs | 317110, 317120, 317130, 317150, 317160, 317180, 317210, 312180, 312190, 312200, 312210, 312220, 312230 |
| Oct 22 | Run 171153 after the SBG session ended | 318500 |
| Oct 31 | Run 084651 has no photos | 308370 |
| Oct 30, Nov 3 | Sessions with C and X sections | 317250, 317300, 311390, 311400, 311420, 311460, 311490, 311580 |

Record how long each day takes and the whole batch, and put both in the report and the docs.

## When done
- Update `README.md`, `CONTEXT.md`, the spec and `095_WhatMyAppDoes\QCDATA.md` (create it if missing).
- Tests pass. Tell Derek what changed and the Batch007 results, then wait for "commit".
