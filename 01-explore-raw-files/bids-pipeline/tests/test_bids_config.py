"""Checks that the notebooks, the bids-config template and bids_config.py agree.

Run either way (in the pygers-meg environment, from pygers-meg's 01-explore-raw-files folder):
    python bids-pipeline/tests/test_bids_config.py
    python -m pytest bids-pipeline/tests

No notebook is run and no real data is touched: each test builds a fake study (a filled-in
copy of the template and an empty raw folder tree) in a temporary folder.

The tests (see tests/README.md for more):
  test_names_match_the_notebooks         every from_config("...") setting in notebooks 01-06 is
                                         provided by the configuration, and nothing extra
  test_values_match_the_notebook_examples  the template's values equal the notebooks' example
                                         values (apart from INTENDED_DIFFERENCES below)
  test_template_lists_its_placeholders   the template as shipped fails only for its EDIT ME /
                                         [yourpath] placeholders and DAYSBACK
  test_filled_template_is_complete       a filled-in copy passes, and its raw files are found
  test_mistakes_are_caught               typical mistakes (misspelled setting, "overwrite: maybe",
                                         "sub-01" as a label, ...) are reported
  test_study_without_sessions            with sessions: false, nothing contains "ses-"
  test_sessions_must_match_the_study     a subject file that disagrees with sessions: is reported
  test_durations_and_extra_columns_are_optional
                                         processing.yaml without events.durations and
                                         events.extra_columns is complete; notebook 04 gets {}
  test_analog_inputs                     analog_inputs: optitrack_state is off (None) by default; the study
                                         or a subject file can name the channel; a non-text value is reported
  test_runs                              a session with runs: gets per-run settings (recording, .edf,
                                         file names with run-NN); 03 and 06 are the same for every run
  test_run_mistakes_are_caught           runs: mistakes (both task_prefix and runs:, a run listed
                                         twice, edf_file "auto" or missing) are reported

If one fails after you changed a notebook, see "When you change a notebook" in
bids-pipeline/README.md.
"""
from __future__ import annotations

import ast
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PIPELINE = HERE.parent
NOTEBOOKS_DIR = PIPELINE.parent    # the notebooks are in the folder above bids-pipeline/
TEMPLATE = PIPELINE / "templates" / "bids-config"
sys.path.insert(0, str(PIPELINE))
import bids_config as bc  # noqa: E402

# Values the template sets on purpose differently from the notebooks' own examples.
INTENDED_DIFFERENCES = {
    ("04", "DAYSBACK"),            # the notebook may pick a random one; the pipeline needs a fixed one
    ("04", "DS_AUTHORS"),          # [] instead of [""] (used only without CITATION.cff)
    ("04", "DS_LICENSE"),          # "CC0" instead of "" (matches the LICENSE text)
    ("04", "CFF_AUTHORS"),         # filled in by the test
    ("04", "CFF_DATE_RELEASED"),   # the date of the newest CHANGES entry instead of today
    ("05-eye", "BLINK_PREVIEW"),       # off in the pipeline unless a study sets it up
}


# ---- what the notebooks ask for ------------------------------------------------------

def notebook_settings_in_code() -> dict:
    """{notebook: {setting: example value or None}} from the from_config() calls in the notebooks."""
    out = {}
    for key, name in bc.NOTEBOOK_FILES.items():
        nb_file, found = NOTEBOOKS_DIR / name, {}
        for cell in json.loads(nb_file.read_text(encoding="utf-8"))["cells"]:
            if cell["cell_type"] != "code":
                continue
            src = "".join(cell["source"])
            calls = [m for m in re.finditer(r"from_config\(([^)]*)\)", src)
                     if "Example:" not in src[max(0, m.start() - 40):m.start()]]
            if not calls:
                continue
            py = "\n".join((re.match(r"\s*", l).group(0) + "pass") if l.lstrip().startswith(("%", "!")) else l
                           for l in src.splitlines())
            cut = py.rfind("\n", 0, calls[0].start()) + 1
            try:
                tree = ast.parse(py[:cut])
            except SyntaxError:
                tree = ast.parse("")
            for m in calls:
                for name in re.findall(r'"([A-Z_0-9]+)"', m.group(1)):
                    value = None
                    for node in ast.walk(tree):
                        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
                            try:
                                value = ("literal", ast.literal_eval(node.value))
                            except Exception:
                                value = None
                    found[name] = value
        out[key] = found
    return out


# ---- a filled-in copy of the template with a fake raw tree ----------------------------

def filled_config(fill=True, sessions=True, fill_dataset=True) -> Path:
    """A filled-in copy of the template with a fake raw tree; sessions=False makes it a study
    without sessions (study.sessions: false, session: null, sourcedata/sub-01/raw/).
    fill_dataset=False leaves the "EDIT ME" values of the dataset description and text/ in place."""
    root = Path(tempfile.mkdtemp())
    cfg_dir = root / "bids-config"
    shutil.copytree(TEMPLATE, cfg_dir, ignore=shutil.ignore_patterns(".*", "__pycache__"))
    if fill:
        for f in cfg_dir.rglob("*"):
            if f.is_file():
                s = f.read_text(encoding="utf-8")
                s = s.replace("/jukebox/[yourpath]/auditory-oddball", str(root))
                s = s.replace("/jukebox/[yourpath]/singularity-containers", "/jukebox/pinsk/singularity-containers")
                if fill_dataset:
                    s = s.replace('family-names: "EDIT ME"', 'family-names: "Test"')
                    s = s.replace('given-names: "EDIT ME"', 'given-names: "Person"')
                    s = s.replace('"EDIT ME: Institution"', '"Test University"')
                    s = re.sub(r'date: "EDIT ME"', 'date: "2026-11-01"', s)
                    s = s.replace("EDIT ME: replace this paragraph with the full legal code text if you are publishing the dataset.\n", "")
                s = s.replace("daysback: null", "daysback: 41234")
                f.write_text(s, encoding="utf-8")
    if not sessions:
        for name, old, new in [("global-study.yaml", "  sessions: true", "  sessions: false"),
                               ("subjects/sub-01.yaml", 'session: "01"', "session: null")]:
            p = cfg_dir / name
            p.write_text(p.read_text(encoding="utf-8").replace(old, new, 1), encoding="utf-8")
    raw = root.joinpath("sourcedata", "sub-01", *(["ses-01"] if sessions else []), "raw")
    for d in ["cMEG", "einscan", "eye", "mri/dcm", "behav"]:
        (raw / d).mkdir(parents=True, exist_ok=True)
    (raw / "eye" / "test.EDF").write_bytes(b"x")
    (raw / "mri" / "dcm" / "IM_0001.dcm").write_bytes(b"x")
    return cfg_dir / "subjects" / "sub-01.yaml"


# ---- tests ---------------------------------------------------------------------------

def test_names_match_the_notebooks():
    wanted = notebook_settings_in_code()
    produced = bc.notebook_settings(bc.load(filled_config()))
    for nb in bc.NOTEBOOKS:
        got = set(produced[nb]) - {"_paths"}
        assert got == set(wanted[nb]), (f"notebook {nb}: missing {sorted(set(wanted[nb]) - got)}, "
                                        f"extra {sorted(got - set(wanted[nb]))}")


def test_notebook_ids_match_their_keys():
    """Each notebook reads its settings from the section named by its NOTEBOOK_ID, which must be
    the notebook's key in bc.NOTEBOOK_FILES (e.g. "05-eye" for 05-eye_Sync_EyeLink_to_MEG.ipynb)."""
    for key, name in bc.NOTEBOOK_FILES.items():
        text = "\n".join("".join(c["source"]) for c in
                         json.loads((NOTEBOOKS_DIR / name).read_text(encoding="utf-8"))["cells"]
                         if c["cell_type"] == "code")
        found = re.findall(r'^NOTEBOOK_ID = "([^"]+)"', text, flags=re.M)
        assert found == [key], f"{name}: NOTEBOOK_ID {found}, expected [{key!r}]"


def test_05_shorthand_in_steps():
    """"05" in steps: is a shorthand for every 05-<device> notebook; an explicit key wins over it."""
    assert bc.expand_step_keys(["04", "05"]) == ["04", "05-eye", "05-optitrack"]
    assert bc.expand_step_keys(["05", "05-eye"]) == ["05-eye", "05-optitrack"]
    assert bc.expand_step_keys(["05-optitrack", "05"]) == ["05-optitrack", "05-eye"]
    assert bc.expand_step_keys(["07"]) == ["07"]                 # not a notebook: left for the caller to report
    steps = {"01": True, "02": True, "03": True, "04": True, "05": False, "06": True}
    assert bc.normalize_steps(steps)["05-eye"] is False and "05" not in bc.normalize_steps(steps)
    assert bc.normalize_steps(steps)["05-optitrack"] is False
    steps = dict(steps, **{"05-eye": True})
    assert bc.normalize_steps(steps)["05-eye"] is True           # the explicit key wins
    assert bc.normalize_steps("oops") == "oops"                  # a mistake is left for the schema check
    # Through load(): an older global-study.yaml with "05": true still works, and the plain template too
    subject_file = filled_config()
    study_file = subject_file.parent.parent / "global-study.yaml"
    study_file.write_text(study_file.read_text(encoding="utf-8").replace('"05-eye": true', '"05": true', 1), encoding="utf-8")
    cfg = bc.load(subject_file)
    assert cfg.study["steps"]["05-eye"] is True and "05" not in cfg.study["steps"]
    assert cfg.study["steps"]["05-optitrack"] is True                  # the shorthand turns on both
    assert bc.check(cfg) == [] or not any("steps" in p for p in bc.check(cfg))


def test_steps_without_05_are_reported():
    subject_file = filled_config()
    study_file = subject_file.parent.parent / "global-study.yaml"
    study_file.write_text(study_file.read_text(encoding="utf-8").replace('  "05-eye": true', '  "07": true', 1), encoding="utf-8")
    problems = bc.check(bc.load(subject_file))
    assert any("steps" in p and "05-eye" in p for p in problems), problems


def test_values_match_the_notebook_examples():
    wanted = notebook_settings_in_code()
    produced = bc.notebook_settings(bc.load(filled_config()))
    differences = []
    for nb, settings in wanted.items():
        for name, example in settings.items():
            if example is None or (nb, name) in INTENDED_DIFFERENCES:
                continue
            value = example[1]
            if isinstance(value, tuple):
                value = list(value)
            if produced[nb][name] != value:
                differences.append(f"{nb} {name}: notebook {value!r:.60} vs template {produced[nb][name]!r:.60}")
    assert not differences, "\n".join(differences)


def test_template_lists_its_placeholders():
    cfg = bc.load(filled_config(fill=False))
    problems = bc.check(cfg)
    assert problems, "the template as shipped should not pass"
    # What stops the run: the paths ([yourpath]) and DAYSBACK; "EDIT ME" only as a reminder
    assert all("[yourpath]" in p or "daysback" in p for p in problems), problems
    todos = bc.publication_todos(cfg)
    assert todos and all("EDIT ME" in t for t in todos), todos


def test_dataset_description_placeholders_dont_stop_the_run():
    cfg = bc.load(filled_config(fill_dataset=False))
    assert bc.check(cfg) == []
    todos = bc.publication_todos(cfg)
    assert any("citation.authors" in t for t in todos) and any("LICENSE" in t for t in todos), todos
    # The release date still "EDIT ME": CITATION.cff gets today's date instead
    assert bc.notebook_settings(cfg)["04"]["CFF_DATE_RELEASED"] is None


def test_filled_template_is_complete():
    cfg = bc.load(filled_config())
    assert bc.check(cfg) == []
    assert bc.publication_todos(cfg) == []
    inputs = bc.find_inputs(cfg)
    assert inputs["edf_file"].name == "test.EDF"
    assert inputs["dicom_template"] == "sub-{subject}/ses-{session}/raw/mri/dcm/*.dcm"


def _problems_after(file, old, new):
    subject_file = filled_config()
    p = subject_file.parent.parent / file
    text = p.read_text(encoding="utf-8")
    assert old in text, (file, old)
    p.write_text(text.replace(old, new, 1), encoding="utf-8")
    return bc.check(bc.load(subject_file))


def test_mistakes_are_caught():
    cases = [
        ("processing.yaml", "  keep_work: false", "  keep_wrok: false", "misspelled"),
        ("global-study.yaml", "  overwrite: true", "  overwrite: maybe", "true or false"),
        ("processing.yaml", "    error feedback: 32\n", "    error feedback: 32\n    button: 64\n", "no description"),
        ("processing.yaml", '    blink_cue: "blink"', '    blink_cue: "blinks"', "name_map"),
        ("subjects/sub-01.yaml", '  handedness: "right"', '  handedness: "right"\n  weight: 70', "participants_columns"),
        ("text/README.md", "## Task: {task}", "## Task: {task_name}", "unknown placeholder"),
        ("subjects/sub-01.yaml", 'subject: "01"', 'subject: "sub-01"', "letters and digits"),
        ("global-study.yaml", '/sourcedata"', '/bids/sourcedata"', "inside"),
        ("global-study.yaml", 'date: "2026-11-01"', 'date: "Nov 1"', "global-study.yaml: changes[0].date"),
        ("subjects/sub-01.yaml", '  handedness: "right"', '  handedness: "right"\n  hand: "x"', "describe them in global-study.yaml"),
        ("global-study.yaml", '  pydeface_sif: "/jukebox/pinsk/singularity-containers/pydeface/pydeface-2026-08-10.sif"',
         "  pydeface_sif: null", "needed because data.mri"),
    ]
    for file, old, new, expect in cases:
        problems = _problems_after(file, old, new)
        assert any(expect in p for p in problems), (expect, problems)


def test_study_without_sessions():
    cfg = bc.load(filled_config(sessions=False))
    assert bc.check(cfg) == []
    inputs = bc.find_inputs(cfg)
    assert inputs["dicom_template"] == "sub-{subject}/raw/mri/dcm/*.dcm"
    settings = bc.notebook_settings(cfg, inputs)
    assert all(s["SESSION"] is None for nb, s in settings.items() if "SESSION" in s)
    assert Path(settings["04"]["FIF_DATA"]).name == "sub-01_task-oddballftcued_meg.fif"
    assert Path(settings["01"]["RAW_DIR"]) == cfg.sourcedata_root / "sub-01" / "raw"
    for nb, s in settings.items():
        for name in s.get("_paths", []):
            assert "ses-" not in str(s[name] or ""), (nb, name, s[name])


def test_sessions_must_match_the_study():
    subject_file = filled_config(sessions=False)
    p = subject_file.parent.parent / "global-study.yaml"
    p.write_text(p.read_text(encoding="utf-8").replace("  sessions: false", "  sessions: true"), encoding="utf-8")
    assert any("session is empty" in x for x in bc.check(bc.load(subject_file)))
    subject_file = filled_config()
    p = subject_file.parent.parent / "global-study.yaml"
    p.write_text(p.read_text(encoding="utf-8").replace("  sessions: true", "  sessions: false"), encoding="utf-8")
    assert any("set session: null" in x for x in bc.check(bc.load(subject_file)))


def with_runs(subject_file: Path, edf_files=("R1.EDF", "R2.EDF")) -> Path:
    """Turn filled_config()'s subject file into a session with two runs: runs 01 and 02, each with
    its own recording and .edf (None: that run has no eye tracking). The .edf files are created."""
    text = subject_file.read_text(encoding="utf-8")
    text = text.replace('  task_prefix: "20260929_134022"        # the task recording (one run; see "Several runs" below)\n', "")
    text = text.replace('  edf_file: "auto"\n', "")
    runs = "runs:\n"
    for i, edf in enumerate(edf_files, 1):
        runs += f'  - run: "0{i}"\n    task_prefix: "20260929_14{i}000"\n    edf_file: {"null" if edf is None else repr(edf)}\n'
    subject_file.write_text(text + "\n" + runs, encoding="utf-8")
    eye = subject_file.parent.parent.parent / "sourcedata" / "sub-01" / "ses-01" / "raw" / "eye"
    (eye / "test.EDF").unlink()
    for edf in edf_files:
        if edf:
            (eye / edf).write_bytes(b"x")
    return subject_file


def test_runs():
    cfg = bc.load(with_runs(filled_config()))
    assert bc.check(cfg) == []
    assert cfg.run_labels == ["01", "02"]
    inputs = bc.find_inputs(cfg)
    assert inputs["edf_file"] is None and inputs["edf_files"]["02"].name == "R2.EDF"
    one, two = bc.notebook_settings(cfg, inputs, run="01"), bc.notebook_settings(cfg, inputs, run="02")
    assert all(two[nb]["RUN"] == "02" for nb in ("01", "02", "04", "05-eye"))
    assert two["01"]["DATA_PREFIX"] == "20260929_142000" and two["01"]["ER_PREFIX"] == "20260929_125813"
    assert Path(two["02"]["EDF_FILE"]).name == "R2.EDF"
    assert Path(two["04"]["FIF_DATA"]).name == "sub-01_ses-01_task-oddballftcued_run-02_meg.fif"
    assert Path(two["04"]["FIF_EMPTYROOM"]).name == "sub-01_ses-01_task-noise_meg.fif"   # shared
    assert one["03"] == two["03"] and one["06"] == two["06"]
    # The shared empty room: converted by the first run's 01; each run's 04 knows the other runs' candidates
    assert one["01"]["CONVERT_EMPTYROOM"] and not two["01"]["CONVERT_EMPTYROOM"]
    assert list(two["04"]["OTHER_RUN_CANDIDATES"]) == ["01"]
    assert two["04"]["OTHER_RUN_CANDIDATES"]["01"].endswith("task-oddballftcued_run-01_meg_bad_channel_candidates.tsv")
    assert bc.notebook_settings(cfg, inputs)["01"]["RUN"] == "01"                      # default: first run
    # A run without eye tracking
    cfg = bc.load(with_runs(filled_config(), edf_files=("R1.EDF", None)))
    assert bc.check(cfg) == []
    assert bc.notebook_settings(cfg, bc.find_inputs(cfg), run="02")["02"]["EDF_FILE"] is None


def test_run_mistakes_are_caught():
    def problems(edit):
        subject_file = with_runs(filled_config())
        subject_file.write_text(edit(subject_file.read_text(encoding="utf-8")), encoding="utf-8")
        return bc.check(bc.load(subject_file))
    cases = [
        (lambda t: t.replace('emptyroom_prefix: "20260929_125813"',
                             'emptyroom_prefix: "20260929_125813"\n  task_prefix: "x"'), "not both"),
        (lambda t: t.replace('run: "02"', 'run: "01"'), "more than once"),
        (lambda t: t.replace("edf_file: 'R2.EDF'", 'edf_file: "auto"'), "can't tell"),
        (lambda t: t.replace("    edf_file: 'R2.EDF'\n", ""), "has no edf_file"),
        (lambda t: t.replace('run: "02"', 'run: "run-02"'), "letters and digits"),
        (lambda t: t.replace("runs:\n", "runz:\n"), "misspelled"),
    ]
    for edit, expect in cases:
        found = problems(edit)
        assert any(expect in p for p in found), (expect, found)
    # Neither a task_prefix nor runs:
    subject_file = filled_config()
    subject_file.write_text(subject_file.read_text(encoding="utf-8").replace(
        '  task_prefix: "20260929_134022"', ""), encoding="utf-8")
    assert any("no task recording" in p for p in bc.check(bc.load(subject_file)))


def test_durations_and_extra_columns_are_optional():
    subject_file = filled_config()
    processing = subject_file.parent.parent / "processing.yaml"
    text = processing.read_text(encoding="utf-8")
    start, end = text.index("  durations:"), text.index("  # How the stimuli were presented")
    processing.write_text(text[:start] + text[end:], encoding="utf-8")     # both blocks left out
    cfg = bc.load(subject_file)
    assert bc.check(cfg) == []
    nb04 = bc.notebook_settings(cfg)["04"]
    assert nb04["DURATIONS"] == {} and nb04["EXTRA_COLUMNS"] == {}


def test_analog_inputs():
    subject_file = filled_config()
    cfg = bc.load(subject_file)
    assert bc.check(cfg) == []
    assert bc.notebook_settings(cfg)["04"]["OPTITRACK_STATE_CHANNEL"] is None      # off by default
    study = subject_file.parent.parent / "global-study.yaml"
    text = study.read_text(encoding="utf-8")
    assert "  optitrack_state: null" in text
    study.write_text(text.replace("  optitrack_state: null", '  optitrack_state: "optitrack_state"', 1), encoding="utf-8")
    cfg = bc.load(subject_file)
    assert bc.check(cfg) == []
    assert bc.notebook_settings(cfg)["04"]["OPTITRACK_STATE_CHANNEL"] == "optitrack_state"
    # a subject file can switch it off again for a session without OptiTrack
    sj = subject_file.read_text(encoding="utf-8")
    subject_file.write_text(sj + "\nanalog_inputs:\n  optitrack_state: null\n", encoding="utf-8")
    cfg = bc.load(subject_file)
    assert bc.check(cfg) == []
    assert bc.notebook_settings(cfg)["04"]["OPTITRACK_STATE_CHANNEL"] is None
    # a number instead of a channel name is a mistake
    subject_file.write_text(sj + "\nanalog_inputs:\n  optitrack_state: 14\n", encoding="utf-8")
    assert bc.check(bc.load(subject_file)) != []


def _edit(path: Path, old: str, new: str):
    text = path.read_text(encoding="utf-8")
    assert old in text, old
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def optitrack_config() -> Path:
    """filled_config() with the OptiTrack switched on (data.optitrack, analog_inputs.optitrack_state) and
    one .csv in raw/optitrack/. Eye tracking, MRI and behavioral data are off, so find_inputs() only needs the .csv."""
    subject_file = filled_config()
    study = subject_file.parent.parent / "global-study.yaml"
    _edit(study, "  optitrack: false", "  optitrack: true")
    _edit(study, "  optitrack_state: null", '  optitrack_state: "optitrack_state"')
    raw = subject_file.parent.parent.parent / "sourcedata" / "sub-01" / "ses-01" / "raw"
    (raw / "optitrack").mkdir(parents=True, exist_ok=True)
    (raw / "optitrack" / "take1.csv").write_text("x", encoding="utf-8")
    return subject_file


def test_optitrack_is_off_by_default():
    cfg = bc.load(filled_config())
    assert cfg.study["data"]["optitrack"] is False and bc.check(cfg) == []
    # the settings are there anyway, from the template: processing.yaml and facility.yaml
    s = bc.notebook_settings(cfg)["05-optitrack"]
    assert s["ANCHOR"] == "start" and s["SYNC_USE"] == "auto" and s["WINDOW_S"] == 150.0
    assert s["OPTITRACK_MANUFACTURER"] == "NaturalPoint, Inc." and s["OPTITRACK_MODEL"] == "OptiHub 2"
    assert s["EYESYNC_DERIV"] == cfg.processing["eye_sync"]["deriv_name"]     # 05-eye's settings, not new ones
    assert s["ET_PREFIX"] == cfg.processing["eye_sync"]["et_prefix"]
    assert s["OVERWRITE"] == cfg.study["options"]["overwrite"]
    assert "OPTITRACK_CSV" in s["_paths"] and s["OPTITRACK_CSV"] is None      # nothing looked up (data.optitrack: false)
    # a study file written before 05-optitrack existed (no data.optitrack, no "05-optitrack" step)
    subject_file = filled_config()
    study = subject_file.parent.parent / "global-study.yaml"
    text = study.read_text(encoding="utf-8")
    text = "\n".join(l for l in text.split("\n") if not l.startswith(("  optitrack: false", '  "05-optitrack"')))
    study.write_text(text, encoding="utf-8")
    cfg = bc.load(subject_file)
    assert cfg.study["data"]["optitrack"] is False and cfg.study["steps"]["05-optitrack"] is False
    assert bc.check(cfg) == []


def test_optitrack_inputs_and_settings():
    subject_file = optitrack_config()
    cfg = bc.load(subject_file)
    assert bc.check(cfg) == [], bc.check(cfg)
    cfg.study["data"].update(eye_tracking=False, mri=False)      # only the OptiTrack folder is looked up here
    inputs = bc.find_inputs(cfg)
    assert inputs["optitrack_csv_file"].name == "take1.csv"
    s = bc.notebook_settings(cfg, inputs)["05-optitrack"]
    assert Path(s["OPTITRACK_CSV"]).name == "take1.csv" and s["RUN"] is None
    # "auto" with two .csv files can't choose; naming one can
    raw_optitrack = cfg.raw_dir / "optitrack"
    (raw_optitrack / "take2.csv").write_text("x", encoding="utf-8")
    try:
        bc.find_inputs(cfg)
        raise AssertionError("two .csv files with \"auto\" should stop")
    except bc.ConfigError as err:
        assert "take1.csv" in str(err) and "optitrack_csv_file" in str(err)
    _edit(subject_file, "\n# optitrack_csv_file: \"auto\"", '\noptitrack_csv_file: "take2.csv"')
    cfg = bc.load(subject_file)
    cfg.study["data"].update(eye_tracking=False, mri=False)
    assert bc.find_inputs(cfg)["optitrack_csv_file"].name == "take2.csv"
    _edit(subject_file, 'optitrack_csv_file: "take2.csv"', 'optitrack_csv_file: "nothere.csv"')
    cfg = bc.load(subject_file)
    cfg.study["data"].update(eye_tracking=False, mri=False)
    try:
        bc.find_inputs(cfg)
        raise AssertionError("a missing file should stop")
    except bc.ConfigError as err:
        assert "nothere.csv" in str(err) and "take1.csv" in str(err)


def test_optitrack_mistakes_are_caught():
    # the recording-state channel must be named
    subject_file = optitrack_config()
    _edit(subject_file.parent.parent / "global-study.yaml", '  optitrack_state: "optitrack_state"', "  optitrack_state: null")
    assert any("analog_inputs.optitrack_state" in p for p in bc.check(bc.load(subject_file)))
    # ... but a subject file can name it for its own session
    subject_file.write_text(subject_file.read_text(encoding="utf-8") + '\nanalog_inputs:\n  optitrack_state: "optitrack_state"\n',
                            encoding="utf-8")
    assert bc.check(bc.load(subject_file)) == []
    # the optitrack_sync section must be there
    subject_file = optitrack_config()
    processing = subject_file.parent.parent / "processing.yaml"
    text = processing.read_text(encoding="utf-8")
    processing.write_text(text[:text.index("optitrack_sync:")], encoding="utf-8")
    cfg = bc.load(subject_file)
    assert any("optitrack_sync" in p for p in bc.check(cfg))
    assert "05-optitrack" not in bc.notebook_settings(cfg)
    # wrong values
    for old, new in [("anchor: \"start\"", 'anchor: "begin"'), ('sync_use: "auto"', 'sync_use: "best"'),
                     ("sticker_min_r2: 0.5", "sticker_min_r2: 1.5"), ("window_s: 150.0", "window_s: 0"),
                     ('fif_input: "auto"', 'fif_input: "eye"'), ("use_sticker: true", "use_sticker: yes please")]:
        subject_file = optitrack_config()
        _edit(subject_file.parent.parent / "processing.yaml", old, new)
        assert bc.check(bc.load(subject_file)) != [], (old, new)
    # with runs: every run names its .csv (or null); "auto" and a file outside runs: are mistakes
    subject_file = with_runs(optitrack_config())
    problems = bc.check(bc.load(subject_file))
    assert sum("has no optitrack_csv_file" in p for p in problems) == 2, problems
    _edit(subject_file, "    edf_file: 'R1.EDF'", "    edf_file: 'R1.EDF'\n    optitrack_csv_file: \"auto\"")
    _edit(subject_file, "    edf_file: 'R2.EDF'", "    edf_file: 'R2.EDF'\n    optitrack_csv_file: null")
    problems = bc.check(bc.load(subject_file))
    assert any("can't tell" in p and "optitrack_csv_file" in p for p in problems), problems
    subject_file.write_text(subject_file.read_text(encoding="utf-8") + '\noptitrack_csv_file: "take1.csv"\n', encoding="utf-8")
    assert any("outside runs" in p for p in bc.check(bc.load(subject_file)))


def test_optitrack_runs():
    subject_file = with_runs(optitrack_config())
    _edit(subject_file, "    edf_file: 'R1.EDF'", "    edf_file: 'R1.EDF'\n    optitrack_csv_file: 'take1.csv'")
    _edit(subject_file, "    edf_file: 'R2.EDF'", "    edf_file: 'R2.EDF'\n    optitrack_csv_file: null")    # no OptiTrack in run 02
    cfg = bc.load(subject_file)
    assert bc.check(cfg) == [], bc.check(cfg)
    inputs = bc.find_inputs(cfg)
    assert inputs["optitrack_csv_files"]["01"].name == "take1.csv" and inputs["optitrack_csv_files"]["02"] is None
    one, two = bc.notebook_settings(cfg, inputs, run="01"), bc.notebook_settings(cfg, inputs, run="02")
    assert one["05-optitrack"]["RUN"] == "01" and Path(one["05-optitrack"]["OPTITRACK_CSV"]).name == "take1.csv"
    assert two["05-optitrack"]["RUN"] == "02" and two["05-optitrack"]["OPTITRACK_CSV"] is None


if __name__ == "__main__":
    failed = 0
    for name, func in list(globals().items()):
        if name.startswith("test_") and callable(func):
            try:
                func()
                print(f"PASS  {name}")
            except AssertionError as err:
                failed += 1
                print(f"FAIL  {name}\n      {err}")
    sys.exit(1 if failed else 0)
