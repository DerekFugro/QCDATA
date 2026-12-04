"""Phase 5: the window. Offscreen smoke tests plus the Qt-free parts
(remembered folders, view models, settings file)."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from qcdata.config.schema import ConfigError, load_config, save_settings
from qcdata.core import engine
from qcdata.core.report_data import build
from qcdata.gui import state as state_mod
from qcdata.gui import view_models as vm
from tests.fixtures import FakeDay, FakeRun, build as build_drive

DAY = "20261017"


def rid(i: int) -> str:
    return f"{DAY}.15{i:02d}00"


def drive(tmp_path, **kw):
    runs = kw.pop("runs", None) or [FakeRun(rid(1), section="301630"), FakeRun(rid(2), section="301640")]
    return build_drive(tmp_path / "F", [FakeDay(day="20261016", runs=[FakeRun("20261016.150000")]),
                                        FakeDay(runs=runs, logs=True, **kw)])


# ------------------------------------------------------------- no Qt needed
def test_remembered_folder_drive_fallback():
    there = {"G:\\Batch7"}.__contains__
    assert state_mod.resolve_remembered("F:\\Batch7", ("F:", "G:"), there) == \
        ("G:\\Batch7", "Found your last folder on G: instead of F:")
    assert state_mod.resolve_remembered("F:\\", ("F:", "G:"), {"G:\\"}.__contains__)[0] == "G:\\"
    folder, msg = state_mod.resolve_remembered("F:\\Batch7", ("F:", "G:"), lambda p: False)
    assert folder == "" and "isn't there" in msg
    assert state_mod.resolve_remembered("", ("F:",), there) == ("", "")
    assert state_mod.first_data_drive(("F:", "G:"), {"G:\\"}.__contains__) == "G:\\"


def test_state_file_round_trip_and_never_touches_config(tmp_path):
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text("expected_step_mm: 750\n", encoding="utf-8")
    p = tmp_path / "qcdata_state.json"
    assert state_mod.save_state(state_mod.State("F:\\", "D:\\logs"), p)
    assert state_mod.load_state(p) == state_mod.State("F:\\", "D:\\logs")
    assert cfg_file.read_text(encoding="utf-8") == "expected_step_mm: 750\n"
    p.write_text("not json", encoding="utf-8")
    assert state_mod.load_state(p) == state_mod.State()


def test_save_settings_keeps_comments_and_validates(tmp_path):
    p = tmp_path / "config.yaml"
    p.write_text("# my note\nexpected_step_mm: 750\nthresholds:\n  c6_warn_m: 3.0   # tail\n", encoding="utf-8")
    save_settings(p, {"thresholds.c6_warn_m": 4.5, "thresholds.c19_fail_m": 9.0, "expected_acs_version": "2.7.0.1"})
    text = p.read_text(encoding="utf-8")
    assert "# my note" in text and "c6_warn_m: 4.5   # tail" in text
    cfg = load_config(p)
    assert (cfg.thresholds.c6_warn_m, cfg.thresholds.c19_fail_m, cfg.expected_acs_version) == (4.5, 9.0, "2.7.0.1")
    with pytest.raises(ConfigError):
        save_settings(p, {"thresholds.c6_warn_m": 99.0})          # above the FAIL limit
    assert load_config(p).thresholds.c6_warn_m == 4.5              # nothing was written


def test_view_models_lead_with_sections(tmp_path, cfg):
    runs = [FakeRun(rid(1), section="301630", drop_photos=(5,)), FakeRun(rid(2), section="301640", end_m=11.5),
            FakeRun(rid(3), section="301650")]
    root = build_drive(tmp_path / "F", [FakeDay(runs=runs, sbg_session=False)])
    data = build(engine.run(root, cfg, days=[DAY]))
    cards = vm.section_cards(data)
    assert [(c.severity, c.title) for c in cards] == [("FAIL", "Section 301630"), ("WARN", "Section 301640")]
    assert cards[0].chip == "RE-COLLECT" and rid(1) in cards[0].where
    assert vm.banner(data).text.startswith("PROBLEM FOUND - 1 section(s) to re-collect")
    assert "1 section(s) to re-collect" in vm.summary_text(data)
    assert any("No SBG recording folders" in c.message for c in vm.other_cards(data))
    assert len(vm.collected_rows(data)) == 3 and len(vm.session_rows(data)) == 3


# ------------------------------------------------------------- the window (offscreen)
@pytest.fixture(scope="module")
def app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, tmp_path, monkeypatch):
    monkeypatch.setattr(state_mod, "state_path", lambda: tmp_path / "qcdata_state.json")
    monkeypatch.setenv("QCDATA_CONFIG", str(tmp_path / "config.yaml"))
    from qcdata.gui.main_window import MainWindow
    w = MainWindow()
    yield w
    w.run_screen.wait_for_worker()
    w.close()


def run_check(app, window, root):
    rs = window.run_screen
    assert rs.set_folder(str(root))
    rs.start_check()
    assert rs.is_busy()
    rs.wait_for_worker()
    for _ in range(50):                      # deliver the queued signals from the worker thread
        app.processEvents()
        if not rs.is_busy():
            break
    assert not rs.is_busy()


def test_window_opens_with_nothing_chosen(window):
    rs = window.run_screen
    assert window.tabs.count() == 3 and not rs.check_button.isEnabled()
    assert rs.days_list.count() == 0 and rs.verdict_banner.isHidden()
    assert not rs.set_folder(str(window.run_screen))          # not a folder: plain message, no crash
    assert "doesn't exist" in rs.status_label.text()


def test_days_list_newest_ticked(window, tmp_path):
    rs = window.run_screen
    assert rs.set_folder(str(drive(tmp_path)))
    assert rs.days_list.count() == 2 and rs.selected_days() == [DAY] and rs.check_button.isEnabled()
    rs._on_select_all_button_clicked()
    assert rs.selected_days() == ["20261016", DAY]
    rs._on_select_none_button_clicked()
    assert rs.selected_days() == [] and not rs.check_button.isEnabled()


@pytest.mark.parametrize("kw,verdict,word", [
    ({}, "PASS", "PASS - all 2 section(s) are fine"),
    ({"acs_version": "9.9.9.9"}, "WARN", "NEEDS A LOOK"),
    ({"session_zero": "all"}, "FAIL", "PROBLEM FOUND - 2 section(s) to re-collect"),
])
def test_one_button_check_shows_banner_and_section_list(app, window, tmp_path, kw, verdict, word):
    from qcdata.gui import styles
    root = drive(tmp_path, **kw)
    run_check(app, window, root)
    rs, res = window.run_screen, window.results_screen
    assert word in rs.verdict_banner.text() and not rs.verdict_banner.isHidden()
    assert styles.VERDICT_COLOR[verdict] in rs.verdict_banner.styleSheet()
    assert window.tabs.currentIndex() == 1 and not rs.open_report_button.isHidden()
    assert list((root / "_QCDATA").glob("QCDATA_Report_*.html"))
    recollect = 2 if verdict == "FAIL" else 0
    assert res.sections_layout.count() == recollect + 1          # + the green "fine" line
    assert res.collected_table.rowCount() == 2
    assert state_mod.load_state(state_mod.state_path()).folder == str(root)


def test_rerun_leaves_no_leaked_widgets(app, window, tmp_path):
    root = drive(tmp_path, session_zero="all")
    counts = []
    for _ in range(2):
        run_check(app, window, root)
        app.processEvents()
        res = window.results_screen
        counts.append((res.sections_layout.count(), res.findings_layout.count(), res.collected_table.rowCount(),
                       len(res.sections_list.findChildren(type(res.sections_list), "card"))))
    assert counts[0] == counts[1] and counts[0][0] == 3


def test_settings_edit_persists(window, tmp_path):
    s = window.settings_screen
    s._fields["c19_fail_m"].setValue(9.5)
    s.acs_version_input.setText("2.7.0.1")
    s._on_save_button_clicked()
    assert "Saved" in s.status_label.text()
    cfg = load_config(tmp_path / "config.yaml")
    assert cfg.thresholds.c19_fail_m == 9.5 and cfg.expected_acs_version == "2.7.0.1"
    rows = s.form_layout.rowCount()
    s._on_reset_button_clicked()
    assert load_config(tmp_path / "config.yaml").thresholds.c19_fail_m == 8.0
    assert s.form_layout.rowCount() == rows                       # rebuilt, not duplicated

# ------------------------------------------------------------- what to check (the five tick boxes)
def test_every_check_is_in_exactly_one_group():
    from qcdata.core import groups
    from qcdata.core.checks import REGISTRY
    grouped = [c for g in groups.GROUPS for c in g.checks]
    assert sorted(grouped) == sorted(c.id for c in REGISTRY) and len(grouped) == len(set(grouped))
    assert groups.clean(["sbg", "nonsense", "photos"]) == ("photos", "sbg")


def test_skipped_group_is_not_checked_and_the_report_says_so(tmp_path, cfg):
    from qcdata.core.report.render import render_html
    root = drive(tmp_path, session_zero="all")                    # SBG files full of zeros: a FAIL
    full = engine.run(root, cfg, days=[DAY])
    part = engine.run(root, cfg, days=[DAY], skip_groups=("sbg", "technical"))
    assert full.verdict.value == "FAIL" and part.verdict.value == "PASS"
    ids = {f.check_id for f in part.days[DAY].findings}
    assert not ids & {"C20", "C21", "C8", "C9", "C16", "C17"}
    assert part.days[DAY].data.sbg_scan_bytes == 0                # the slow read was skipped too
    data = build(part)
    assert data["not_checked"] == ["SBG", "Technical info"] and build(full)["not_checked"] == []
    assert "NOT CHECKED: SBG, Technical info" in vm.banner(data).text
    assert "NOT CHECKED this time: SBG, Technical info." in render_html(data, "images.csv", "findings.json")
    assert "NOT CHECKED" not in render_html(build(full), "images.csv", "findings.json")


def test_tick_boxes_choose_what_is_checked_and_are_remembered(app, window, tmp_path):
    rs = window.run_screen
    assert list(rs.group_boxes) == ["paperwork", "photos", "lasers", "sbg", "technical"]
    assert rs.skip_groups() == () and all(b.isChecked() for b in rs.group_boxes.values())
    root = drive(tmp_path, session_zero="all")
    rs.group_boxes["sbg"].setChecked(False)
    run_check(app, window, root)
    assert "PASS" in rs.verdict_banner.text() and "NOT CHECKED: SBG" in rs.verdict_banner.text()
    assert state_mod.load_state(state_mod.state_path()).skip_groups == ("sbg",)
    rs.set_skip_groups(())
    run_check(app, window, root)
    assert "PROBLEM FOUND" in rs.verdict_banner.text() and "NOT CHECKED" not in rs.verdict_banner.text()


def test_nothing_ticked_cannot_start_a_check(window, tmp_path):
    rs = window.run_screen
    assert rs.set_folder(str(drive(tmp_path))) and rs.check_button.isEnabled()
    rs.set_skip_groups(["paperwork", "photos", "lasers", "sbg", "technical"])
    assert not rs.check_button.isEnabled() and "at least one" in rs.status_label.text()
    rs.start_check()
    assert not rs.is_busy()
    rs.group_boxes["photos"].setChecked(True)
    assert rs.check_button.isEnabled()
