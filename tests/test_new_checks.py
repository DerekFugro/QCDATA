"""C18-C23, the section-first report, and the raw SBG scanner - each triggered on
purpose on a synthetic drive (Specs/QCDATA_Next_Changes.md)."""

from __future__ import annotations

from pathlib import Path

from qcdata.cli.main import main
from qcdata.core import engine
from qcdata.core.engine import by_section
from qcdata.core.model import Severity
from qcdata.core.parsers.sbg_raw import scan_file, scan_zeros, utc_range
from qcdata.core.report_data import build, short_reason
from tests.fixtures import FakeDay, FakeRun, build as build_drive, session_bytes

DAY = "20261017"


def rid(i: int) -> str:
    return f"{DAY}.15{i:02d}00"


def check(tmp_path: Path, runs, cfg, **day_kw):
    root = build_drive(tmp_path / "F", [FakeDay(runs=runs, **day_kw)])
    res = engine.run(root, cfg, days=[DAY])
    return res, res.days[DAY]


def crew(r, cid):
    return [f for f in by_section(r)["crew"] if f.check_id == cid]


# ------------------------------------------------------------- raw SBG scanner
def test_scan_zeros_finds_where_the_data_stops(tmp_path):
    good = session_bytes(1_792_000_000, 1_792_000_100)
    p = tmp_path / "x.000"
    p.write_bytes(good + b"\x00" * 50_000)
    assert scan_zeros(p, chunk=4096) == (len(good) + 50_000, len(good))
    first, last = utc_range(p, len(good))
    assert (first, last) == (1_792_000_000, 1_792_000_100)
    z = tmp_path / "z.000"
    z.write_bytes(b"\x00" * 10_000)
    s = scan_file(z, with_utc=True)
    assert s.all_zero and s.first_utc is None and s.part == 0
    assert scan_file(tmp_path / "missing.000").error


# ------------------------------------------------------------- C18 / C19
def test_clean_day_has_no_c18_to_c23_findings(tmp_path, cfg):
    _, r = check(tmp_path, [FakeRun(rid(1)), FakeRun(rid(2), photos=30)], cfg, logs=True)
    assert [f for f in by_section(r)["crew"] if int(f.check_id[1:]) >= 18] == []
    assert r.verdict is Severity.PASS


def test_c18_laser_starts_late_while_moving(tmp_path, cfg):
    runs = [FakeRun(rid(1), photos=20, laser_start_pulse={"R": 5}),             # 2.4 s x 1.5 m/s = 3.6 m
            FakeRun(rid(2), photos=30, laser_start_pulse={"L": 14, "R": 14})]   # 6.9 s -> 10.35 m
    _, r = check(tmp_path, runs, cfg)
    by = {f.run.value: f for f in crew(r, "C18")}
    a, b = by[rid(1)], by[rid(2)]
    assert a.severity is Severity.WARN and a.subject == "right laser" and a.details["where"] == "start"
    assert abs(a.details["missing_m"] - 3.6) < 0.1 and "first 3.6 m has no laser data" in a.message_plain
    assert b.severity is Severity.FAIL and b.details["sides"] == ["L", "R"] and "both lasers start" in b.message_plain


def test_c18_ignores_a_late_laser_when_the_van_is_standing(tmp_path, cfg):
    # same late laser, but no wheel speed file: nothing to measure, nothing reported
    _, r = check(tmp_path, [FakeRun(rid(1), photos=20, laser_start_pulse={"R": 5}, odometer=False)], cfg)
    assert crew(r, "C18") == []


def test_c19_gap_at_start_middle_and_end(tmp_path, cfg):
    runs = [FakeRun(rid(1), photos=20, moving_before_s=4.0),      # 6 m before the first photo
            FakeRun(rid(2), photos=20, pulse_gap=(5, 6.0)),       # 6.5 s between two photos -> 9.75 m
            FakeRun(rid(3), photos=20, moving_after_s=5.0)]       # 7.5 m after the last photo
    _, r = check(tmp_path, runs, cfg)
    by = {f.run.value: f for f in crew(r, "C19")}
    s, m, e = by[rid(1)], by[rid(2)], by[rid(3)]
    assert s.severity is Severity.WARN and s.details["where"] == "start" and abs(s.details["missing_m"] - 6.0) < 0.1
    assert "both cameras start" in s.message_plain and "about 8 photo(s) missing at the start" in s.message_plain
    assert m.severity is Severity.FAIL and abs(m.details["gap_m"] - 9.75) < 0.1
    assert (m.details["before_file"], m.details["after_file"]) == ("000000004500.jpg", "000000005250.jpg")
    assert "about 12 photo(s) never taken" in m.message_plain
    assert e.severity is Severity.WARN and e.details["where"] == "end" and abs(e.details["missing_m"] - 7.5) < 0.1


# ------------------------------------------------------------- C20 SBG zeros
def test_c20_recording_all_zeros(tmp_path, cfg):
    _, r = check(tmp_path, [FakeRun(rid(1)), FakeRun(rid(2))], cfg, session_zero="all")
    [f] = [f for f in crew(r, "C20") if f.details.get("kind") == "all_zero"]
    assert f.severity is Severity.FAIL and "every file is full of zeros" in f.message_plain
    assert "the settings (.json) file too" in f.message_plain and rid(1) in f.message_plain
    # ... and each session is then reported as having no GPS
    assert {x.run.value for x in crew(r, "C21")} == {rid(1), rid(2)}
    assert all("full of zeros" in x.message_plain for x in crew(r, "C21"))


def test_c20_recording_turns_to_zeros(tmp_path, cfg):
    _, r = check(tmp_path, [FakeRun(rid(1)), FakeRun(rid(4))], cfg, session_zero="tail")
    [f] = crew(r, "C20")
    assert f.severity is Severity.FAIL and f.details["kind"] == "zero_tail"
    assert "is real data up to" in f.message_plain and "The last good record is at" in f.message_plain
    assert f"Sessions in the lost time: session {rid(4)}" in f.message_plain
    assert f.details["good_bytes"] > 0 and f.details["last_good_utc"].count(":") == 2
    # a damaged file can't be used at all, so the session in its good half is lost too
    assert {x.run.value for x in crew(r, "C21")} == {rid(1), rid(4)}


def test_c20_datalogger_files_of_zeros(tmp_path, cfg):
    runs = [FakeRun(rid(1), zero_files=("diag.txt",)), FakeRun(rid(2), zero_files=("*",)), FakeRun(rid(3))]
    _, r = check(tmp_path, runs, cfg)
    by = {f.run.value: f for f in crew(r, "C20")}
    assert set(by) == {rid(1), rid(2)}
    assert by[rid(1)].details["files"] == ["diag.txt"] and by[rid(1)].severity is Severity.FAIL
    assert "every file checked is full of zeros" in by[rid(2)].message_plain
    note = next(f for f in by_section(r)["technical"] if f.check_id == "C20" and "scan_bytes" in f.details)
    assert note.details["scan_bytes"] > 0 and r.data.sbg_scan_seconds >= 0


def test_sbg_read_can_be_skipped(tmp_path, cfg):
    root = build_drive(tmp_path / "F", [FakeDay(runs=[FakeRun(rid(1))], session_zero="all")])
    r = engine.run(root, cfg, days=[DAY], read_sbg_raw=False).days[DAY]
    assert [f for f in r.findings if f.check_id in ("C20", "C21")] == []


# ------------------------------------------------------------- C21 SBG covers every run
def test_c21_run_after_the_recording_ended(tmp_path, cfg):
    _, r = check(tmp_path, [FakeRun(rid(1)), FakeRun(rid(5))], cfg, session_ends_before=rid(5))
    [f] = crew(r, "C21")
    assert f.run.value == rid(5) and f.severity is Severity.FAIL
    assert "has no SBG recording" in f.message_plain and "before this session started" in f.message_plain
    assert "Re-collect section 300000 before you leave the area" in f.what_to_do
    assert f.details["estimated"] is False


def test_c21_time_estimated_when_utctime_is_zeros(tmp_path, cfg):
    runs = [FakeRun(rid(1)), FakeRun(rid(5), zero_files=("utcTime.txt",))]
    _, r = check(tmp_path, runs, cfg, session_ends_before=rid(5))
    [f] = crew(r, "C21")
    assert f.run.value == rid(5) and f.details["estimated"] is True and "about 19:05:0" in f.message_plain


def test_c21_empty_folder_missing_part_and_no_recordings(tmp_path, cfg):
    _, r = check(tmp_path / "a", [FakeRun(rid(1))], cfg, session_empty=True)
    msgs = [(f.severity, f.message_plain) for f in crew(r, "C21")]
    assert any(s is Severity.WARN and "is empty - nothing was recorded" in m for s, m in msgs)
    assert any(s is Severity.FAIL and "recording folder" in m and "is empty." in m for s, m in msgs)

    _, r = check(tmp_path / "b", [FakeRun(rid(1))], cfg, session_missing_part=True)
    [f] = crew(r, "C21")
    assert f.severity is Severity.WARN and "missing an hourly file (.001)" in f.message_plain

    _, r = check(tmp_path / "c", [FakeRun(rid(1)), FakeRun(rid(2))], cfg, sbg_session=False)
    [f] = crew(r, "C21")
    assert f.severity is Severity.WARN and f.run is None and "No SBG recording folders" in f.message_plain


# ------------------------------------------------------------- C22 mixed C / X session
def test_c22_session_with_kept_and_deleted_sections_is_still_checked(tmp_path, cfg):
    runs = [FakeRun(rid(1), section="317250", extra_daily=(("317300", "C"), ("317260", "X")), drop_photos=(5,)),
            FakeRun(rid(2), status="X", section="311000", extra_daily=(("311010", "X"),), images=False)]
    res, r = check(tmp_path, runs, cfg)
    [f] = crew(r, "C22")
    assert f.severity is Severity.WARN and f.details == {"kept": ["317250", "317300"], "deleted": ["317260"]}
    assert r.stats["runs_checked"] == 1 and r.stats["runs_deleted_by_crew"] == 1
    # checked normally: the injected photo hole is found, and names both kept sections
    c5 = crew(r, "C5")
    assert c5 and all("(sections 317250, 317300)" in x.message_plain for x in c5)
    explained = [x.message_plain for x in by_section(r)["explained"]]
    assert any("Section 317260 of session" in m and "other sections were checked" in m for m in explained)
    assert sum("was deleted by the crew" in m for m in explained) == 3
    # the all-X session is not checked at all
    assert not [x for x in by_section(r)["crew"] if x.run and x.run.value == rid(2)]
    sec = build(res)["days"][0]["sections"]
    assert [s["section"] for s in sec["recollect"]] == ["317250", "317300"]


# ------------------------------------------------------------- C23 ACS version
def test_c23_acs_version(tmp_path, cfg):
    _, r = check(tmp_path / "a", [FakeRun(rid(1))], cfg)
    assert crew(r, "C23") == []
    assert any("as expected" in f.message_plain for f in by_section(r)["technical"] if f.check_id == "C23")
    _, r = check(tmp_path / "b", [FakeRun(rid(1))], cfg, acs_version="2.6.6.1")
    [f] = crew(r, "C23")
    assert f.severity is Severity.WARN and "2.6.6.1" in f.message_plain and "2.6.5.774" in f.message_plain


# ------------------------------------------------------------- section-first report
def test_report_leads_with_sections(tmp_path, cfg, capsys):
    runs = [FakeRun(rid(1), section="301630", drop_photos=(5,)),            # FAIL -> re-collect
            FakeRun(rid(2), section="301640", end_m=11.5),                  # WARN -> needs a look
            FakeRun(rid(3), section="301650"),                              # fine
            FakeRun(rid(4), status=None, in_export=False)]                  # not in the Daily
    root = build_drive(tmp_path / "F", [FakeDay(runs=runs)])
    data = build(engine.run(root, cfg, days=[DAY]))
    sec = data["days"][0]["sections"]
    assert [(s["section"], s["session"]) for s in sec["recollect"]] == [("301630", rid(1))]
    assert sec["recollect"][0]["km"] == 0.1 and "missing from the middle" in sec["recollect"][0]["reasons"][0]
    assert not sec["recollect"][0]["reasons"][0].startswith("Session")
    assert [s["section"] for s in sec["look"]] == ["301640"]
    assert sec["fine_count"] == 1 and [s["section"] for s in sec["fine"]] == ["301650"]
    assert [s["session"] for s in sec["no_section"]] == [rid(4)]
    assert data["section_totals"]["recollect"] == 1 and data["timing"]["seconds"] >= 0
    assert "seconds" in data["days"][0]["timing"]

    out = tmp_path / "out"
    out.mkdir()
    assert main(["check", str(root), "--out", str(out)]) == 2
    printed = capsys.readouterr().out
    assert "RE-COLLECT section 301630" in printed and "1 section(s) to re-collect" in printed
    html = next(out.glob("QCDATA_Report_*.html")).read_text(encoding="utf-8")
    top = html.index("to re-collect before you leave the area")
    assert top < html.index("need a look") < html.index("section(s) are fine") < html.index('id="day-')
    assert "Sessions with no section" in html and "These are not problems" in html
    assert "Time to check" in html


def test_short_reason_drops_the_lead_in():
    label = "Session 20261017.150100 (section 301630)"
    assert short_reason(f"{label} (ROW): the photos stop 9.0 m before the end.", label) == \
        "ROW camera: The photos stop 9.0 m before the end."
    assert short_reason(f"{label}: the left laser file is missing.", label) == "The left laser file is missing."
    assert short_reason("Something else.", label) == "Something else."
