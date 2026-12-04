# QCDATA

Checks a sidewalk collection drive (`F:\` or `G:\`, or a copied folder with the
same layout) for missing or incomplete data — photos, lasers, SBG, logs — and
writes a plain-language report: **PASS**, **NEEDS A LOOK**, or **PROBLEM FOUND**.

QCDATA only reads the drive. The one thing it adds is a `_QCDATA` folder with the
report files in it. It never changes, moves or deletes anything, and it never
overwrites an earlier report.

**Status:** Phases 1–5 done (parsers, checks, report, command line, the window
for the crew). The window still needs Derek's layout review. Not done: the
packaged exe (Phase 7). QCDATA does not check the database, and will not:
that check (C13, Phase 6) was dropped.

## The goal: sections to re-collect, the same evening

The crew runs QCDATA on the buggy at the end of each day. The report and the
window lead with a short list of **sections to re-collect before they leave the
area**, then sections that need a look, then a count of sections that are fine.
We are paid by section, so everything is named by section first, session second.

## The window

Double-click `launch.bat` (or run `uv run qcdata-gui`).

1. **Run** — choose the drive (remembered next time, even if the drive letter
   changed), tick the day (the newest is ticked), press **Check**.
   Under **What to check** there are five tick boxes, all ticked to start:
   **Paperwork** (C1, C2, C7, C11, C22, C23), **Photos** (C3–C6, C14, C15, C19),
   **Lasers** (C10, C18), **SBG** (C20, C21) and **Technical info** (C8, C9, C16,
   C17). Untick one to leave that kind of data out; unticking SBG also skips the
   slow read of the SBG files. The window and the report then say
   **NOT CHECKED: …**, so a PASS can't be taken for a full pass. The ticks are
   remembered; they do not change `config.yaml`.
2. **Results** — the section list: red **RE-COLLECT** cards, yellow **NEEDS A
   LOOK** cards, one green line for the sections that are fine. Below that, the
   things not tied to one section, the Daily, sessions with no section, and a
   table for the office.
3. **Settings** — the limits the checks use. Saved to `config.yaml`.

## What it checks

The day's **Daily** (`<day>\Daily_*.csv`) decides which sessions count. One
session can have several Daily rows, one per section:

| Daily rows of a session | What QCDATA does |
|---|---|
| at least one `C` (collected) or `V` (verification) | Fully checked |
| some `C`/`V` and some `X` | Fully checked, and pointed out (C22) so the kept sections aren't dropped |
| all `X` (deleted) | Not checked — listed under "Explained by the crew" |
| no Daily row | Not part of the day — listed under "Sessions with no section" |

For every checked session it confirms photos (ROW and Rear), both laser files,
the SBG DataLogger, the export run list and the status messages are there and
agree; counts each photo against the GPS camera pulses (`eventOutA`) to find
dropped photos; and re-checks `QC_Video.csv`. The full list of checks is in
`Specs/QCDATA_Instructions.md`.

Added December 2026 (from the Batch007 review, `Specs/QCDATA_Next_Changes.md`):

| Check | What it finds | Result |
|---|---|---|
| **C18** | A laser starts late or stops early **while the van is moving** (distance from the SBG wheel speed) | more than 1.5 m → NEEDS A LOOK; more than 8 m → PROBLEM |
| **C19** | Photo gaps while the van is moving: at the start, between two photos, or at the end | start/end more than 1.5 m, middle more than 3 m → NEEDS A LOOK; more than 8 m → PROBLEM |
| **C20** | SBG files full of zeros. Reads **every byte** of each raw SBG recording file, its `.json`, and each DataLogger's `eventOutA`, `utcTime`, `nav` and `diag` files | all zeros, or real data that turns to zeros → PROBLEM, with the MB and time of the last good record |
| **C21** | An SBG recording covers every session (the session's `utcTime.txt` time must be inside a whole recording). Also flags empty recording folders and a missing hourly file | no recording → PROBLEM: the session has no GPS and it can't be fixed later |
| **C22** | A session with both kept (`C`) and deleted (`X`) sections | NEEDS A LOOK |
| **C23** | The ACS version in the Daily is not `expected_acs_version` | NEEDS A LOOK (a note if no version is found) |

C18 and C19 were rebuilt from the wording of the November 2026 reports; the
code that made those reports was never pushed. The limits are the ones those
reports imply and may need adjusting when the two copies are compared.

### How long a check takes

Measured 2026-12-04 on Derek's workstation (data on a local drive):

| What | Time |
|---|---|
| Reference day Oct 17 (25 sessions, 8,182 photos, 376 MB of SBG files read byte by byte) | 3 s (15 s the first time, before Windows had the files cached) |
| Reference day Oct 16 (4 sessions, 191 MB of SBG files) | 2 s |
| Batch007 SBG files only: Oct 19 (203 MB) / Oct 20 (107 MB) / Oct 22 (56 MB) | 1.6 s / 2.0 s / 0.2 s |

The target is one day in 1–2 minutes on the buggy's PC. The time for each day,
and for the whole check, is printed in the report. **Not yet measured:** the
buggy's PC, and the whole Batch007 collection (it is on the VM, not on this PC).

## The report files

The report is **section first**: sections to re-collect (red, with the session,
the reason and the km), sections that need a look (yellow), a count of sections
that are fine (green). Sessions with no section (false starts, logger-only
folders, not in the Daily) are listed near the end and are not problems. The
day-by-day detail follows.

Each check adds three new files to `<drive>\_QCDATA\` (or the `--out` folder):

| File | What it is |
|---|---|
| `QCDATA_Report_<name>_<YYYYMMDD-HHMMSS>.html` | The report the crew opens. One file, works offline, prints in black and white. |
| `findings_<name>_<YYYYMMDD-HHMMSS>.json` | The same findings for scripts. |
| `images_<name>_<YYYYMMDD-HHMMSS>.csv` | Every photo with its time (see below). |

`<name>` is the folder name, or for a drive root its volume label. If a file with
that name already exists, QCDATA adds `-2`, `-3`, … instead of overwriting.

If the drive is read-only, nothing is written there; QCDATA says so. Run again
with `--out <another folder>`.

### The per-photo list

One row per photo file: `day, run, view, filename, photo_number, pulse_number,
pulse_device_us, gps_utc, pc_time, local_time, time_source, gap_from_previous_s,
flags`. No time comes from a file date (copying destroyed those).

- `gps_utc` — the GPS time of the camera trigger pulse (about 1 ms).
- `pc_time` — that moment on the van PC's clock: the closest thing to the
  photo's original creation time (about 0.1 s).
- `time_source` — `pulse`, `startup_frame` (photo 1, taken before the first
  pulse), `unverified`, or `none`.

The first few lines start with `#` and explain the columns. In Excel the column
headings are on the row after them.

## Command line

```
qcdata check <drive_or_folder> [--days 20261016,20261017 | --days all]
                               [--logs PATH] [--config PATH] [--json] [--quiet]
                               [--out PATH] [--no-report] [--skip-sbg-read]
qcdata version
```

| Option | Meaning |
|---|---|
| `--days` | Which days to check. Default: the newest day on the drive. `all` checks every day. |
| `--logs` | An extra folder to look in for the van PC's log files, when they aren't in the day folder. |
| `--config` | The settings file to use. |
| `--json` | Print the findings as JSON on stdout and nothing else, so it can be piped. Report files are still written unless `--no-report`. |
| `--quiet` | Print nothing except errors. |
| `--out` | Save the report files in this folder instead of `<drive>\_QCDATA`. Still only adds files. |
| `--no-report` | Don't write any files. |
| `--skip-sbg-read` | Don't read every byte of the SBG files. Faster, but C20 and C21 are skipped. |

There is no option to overwrite anything.

### Exit codes

| Code | Meaning |
|---|---|
| `0` | PASS |
| `1` | NEEDS A LOOK (WARN) |
| `2` | PROBLEM FOUND (FAIL) |
| `3` | Bad usage, or the folder doesn't exist |
| `4` | The folder can't be read, or isn't a collection drive |

WARN and FAIL are separate so a script can treat warnings as advisory. If the
report couldn't be saved (read-only drive), the exit code is still the verdict
and the reason is printed on stderr.

Examples:

```
qcdata check F:\
qcdata check G:\ --days all
qcdata check D:\copies\17thAnd16th --days 20261016,20261017 --logs D:\logs
qcdata check F:\ --json --no-report > findings.json
```

## Settings (`config.yaml`)

Where the settings come from, first match wins: `--config`, then the
`QCDATA_CONFIG` environment variable, then `config.yaml` beside the app, then the
built-in defaults. Any key left out uses its default; an unknown key is an error
(so a typo is caught).

| Key | Default | Meaning |
|---|---|---|
| `data_drives` | `["F:", "G:"]` | Drive letters collection drives show up on. |
| `folders.images` | `Images` | Photo folder at the drive root. |
| `folders.gocator` | `GoCatorData` | Laser folder at the drive root. |
| `folders.sbg` | `SBGData` | SBG folder at the drive root. |
| `pc_names` | `[ARAN01-SERVER, ARANSW1-SERVER]` | PC names in ACS log file names. |
| `local_timezone` | `America/New_York` | Time zone for `local_time` in the photo list. |
| `tai_minus_utc_s` | `37` | Laser `ptpTimestamp` is TAI; this converts it to UTC. |
| `sbg_match_tolerance_s` | `2` | A DataLogger folder may be named up to this many seconds off its run. |
| `expected_step_mm` | `750` | Photo spacing, as a cross-check (the real step is worked out per run). |
| `partial_copy_threshold` | `0.5` | If more than this share of runs has no payload, report one "partly copied" warning instead of one per run. |
| `max_findings_per_check` | `500` | After this many findings from one check, the rest become "…and N more like this." |
| `expected_acs_version` | `2.6.5.774` | The ACS version the Daily should show (C23). |
| `checks.C1` … `checks.C23` | `true` | Turn a check on or off. There is no C12 or C13. |
| `thresholds.c6_warn_m` | `3.0` | Photos stop this many metres short of the run's end → NEEDS A LOOK. |
| `thresholds.c6_fail_m` | `8.0` | … this many metres → PROBLEM FOUND. |
| `thresholds.c10_max_abs_diff` | `25` | Left and right laser row counts may differ by this many rows … |
| `thresholds.c10_max_pct_diff` | `1.0` | … or this percent, whichever is larger. |
| `thresholds.laser_short_pulses` | `2` | Pulses (0.75 m each) a laser may miss at the start or end before it is reported. |
| `thresholds.min_pulse_gap_s` | `0.13` | A pulse closer than this to the previous one gets no photo (normal). |
| `thresholds.normal_end_short` | `2` | Photos short at the end of a run that are normal. |
| `thresholds.stop_s` | `5.0` | A gap between pulses this long counts as a stop. |
| `thresholds.clock_drift_note_s` | `2.0` | PC-vs-GPS clock drift within a day worth noting for the office. |
| `thresholds.frame_log_tolerance_s` | `0.1` | Photo-time self-check: allowed difference from the day's usual camera-log delay. |
| `thresholds.c18_warn_m` / `c18_fail_m` | `1.5` / `8.0` | Metres the van moved with no laser data at the start or end of a session. |
| `thresholds.c19_warn_m` / `c19_fail_m` | `1.5` / `8.0` | Metres the van moved with no photos at the start or end of a session. |
| `thresholds.c19_mid_warn_m` | `3.0` | Metres between two photos in a row → NEEDS A LOOK (`c19_fail_m` → PROBLEM). |
| `thresholds.sbg_zero_tail_kb` | `4` | Zeros at the end of an SBG file, this many KB or more → the file is damaged. |
| `thresholds.sbg_cover_tolerance_s` | `5.0` | A session may start or end this many seconds outside the SBG recording. |

The Settings tab of the window changes `expected_acs_version` and the
`thresholds.*` values. It rewrites only those lines, so comments in the file stay.

## Development

- Double-click `launch.bat` (sets up the environment with `uv` on first run).
- `uv run qcdata check <folder>` · `uv run pytest`
- Tests that use real data read `QCDATA_SAMPLE_ROOT` (default
  `F:\001_BuggyData\001_RawData\100_Signoff`) and skip if it isn't there. The
  reference folder may be named `17thAnd16th` or `17thAnd16th2`.
- The window's tests run with no screen (`QT_QPA_PLATFORM=offscreen`).
- Every report records the code revision that made it
  (`<commit date>-<time>_<commit count>[+changes]`).

The spec is in `Specs/QCDATA_Instructions.md`; the build plan in
`Specs/QCDATA_Phase.md`; orientation in `CONTEXT.md`.
