# bids-pipeline/: the Pygers-MEG-to-BIDS pipeline

Runs the six notebooks in this folder's parent, `01-explore-raw-files/`, as one cluster job, with the
settings for a study taken from YAML files instead of edited into the notebooks.
The notebooks still work on their own exactly as before.

This README explains how the pipeline works and how to change it. Setting up and running
a study is explained in `templates/bids-config/README.md`, which each study copies along
with its configuration.

| File | What it is |
|---|---|
| `facility.yaml` | the Scully MEG lab's settings: hardware, institution, scanner |
| `templates/bids-config/` | the folder a study copies and fills in (see its README.md) |
| `bids_config.py` | reads a study's configuration, checks it, and turns it into the settings each notebook asks for |
| `bids_config.schema.yaml` | the rules each configuration file must follow |
| `run_bids-pipeline.py` | runs the notebooks for one session with papermill and writes the HTML reports |
| `../run_bids-pipeline.sh` | checks a session, then submits `run_bids-pipeline.py` as a Slurm job |
| `tests/` | checks that the template and the notebooks agree, and the step rules |

## Running a session

On scotty, in the `pygers-meg` environment, from pygers-meg's 01-explore-raw-files folder:

```bash
bash run_bids-pipeline.sh /jukebox/<lab>/<study>/bids-config/subjects/sub-01.yaml            # check, then submit
bash run_bids-pipeline.sh /jukebox/<lab>/<study>/bids-config/subjects/sub-01.yaml --check    # only check
bash run_bids-pipeline.sh /jukebox/<lab>/<study>/bids-config/subjects/sub-01.yaml --steps 01 # only notebook 01
```

What happens:

1. **Pre-flight**, on the login node and again in the job: the configuration is checked;
   the raw files the chosen notebooks need are found (cMEG recordings, EinScan files, the
   .edf, the DICOMs, the PsychoPy logs); the software is checked (cmeg2fif version,
   edf2asc, apptainer, and that each of your containers starts); files the chosen
   notebooks need from notebooks that won't run must already exist. Any problem stops
   here, before anything is changed, with the whole list. Warnings (not stops): a
   notebook that won't run whose output is older than its input.
2. **Which notebooks run**: `steps:` in global-study.yaml (or `--steps`), minus those whose data
   the study doesn't have (`data:`). 06 always runs last. Choosing 04 without 05-eye gives a warning (04 rewrites a file
   05-eye completes), but 05-eye isn't added, so you can run your own version of it. The notebooks that bring
   in a peripheral recording are named `05-<device>` (`05-eye` and `05-optitrack` today); a plain `05` in `steps:`
   or `--steps` means all of them. `05-optitrack` runs only if the study has OptiTrack data (`data.optitrack: true`),
   after 05-eye. It needs 04's MEG file and events, not 05-eye: its target-sticker check uses 05-eye's synced FIF
   when that exists and is skipped otherwise.
3. **Running**: each notebook runs with papermill, reading its settings from the run's
   `settings.yaml`. A failed notebook doesn't stop the others, but the notebooks that need
   its output are skipped. 06 runs whenever there is a BIDS dataset.
4. **Lock**: notebooks 03-06 write shared files (the BIDS dataset, the MRI naming rules),
   so before the first of them the job takes a lock (`<study>/.bids.lock`); a second job
   waits. A lock left by a job that no longer runs is removed automatically.
5. **Reports**, in `<session>/reports/<date-time>/` (`reports/latest` points to the newest):
   `index.html` (status, times, failures, the validator's counts), one HTML report per
   notebook (code hidden or shown with a button; `report.hide_code` sets the start),
   the executed notebooks, `settings.yaml`, `config/` (a copy of the configuration files)
   and `pipeline.log`. The Slurm log is `<session>/reports/slurm-<job id>.log`.
6. **Email** (optional): set `slurm.mail_user` in global-study.yaml to get Slurm's email when the job
   ends or fails (`mail_type`, e.g. `["BEGIN", "END", "FAIL"]`).

OptiTrack (optional): if the session was recorded with the OptiTrack motion capture, set
`analog_inputs: optitrack_state:` in global-study.yaml (or a subject file) to the FIF channel that carries
its recording state, `optitrack_state` (BNC 14, named by cMEG2FIF 2.17 or later). Notebook 04 then adds
`optitrack start` and `optitrack stop` events to `_events.tsv` for the edges of that line. `null` (the
default) writes none.

To also bring the motion data into the dataset (notebook `05-optitrack`), set `data.optitrack: true` in
global-study.yaml (it needs `analog_inputs: optitrack_state:` above), put the Motive `.csv` export in
`raw/optitrack/`, and name it in the subject file with `optitrack_csv_file:` (`"auto"` = the one `.csv`
there; the default for a session with one run). The notebook's settings are the `optitrack_sync:` section
of processing.yaml, and the OptiTrack's manufacturer, model, serial number and Motive version are
`optitrack:` in facility.yaml. A study written before this existed has no `data.optitrack` and no
`optitrack_sync:`; it keeps working, with 05-optitrack off. Copy both from the template to use it.

Studies without sessions (`study.sessions: false`, `session: null` in each subject file)
leave out the `ses-` level everywhere: `sourcedata/sub-01/raw/`, `bids/sub-01/meg/`, and
file names without `_ses-01`. Below, "session folder" then means `sourcedata/sub-01/`.

Sessions with several runs (`runs:` in the subject file): notebooks 01, 02, 04, 05-eye and 05-optitrack run once
per run, in the order 01 run-01, 01 run-02, 02 run-01, ..., 03, 04 run-01, ..., 06
(`PER_RUN_STEPS` and `expand_runs()` in `run_bids-pipeline.py`). Each run has its own settings file
(`settings_run-01.yaml`, ...; 03 and 06 read the first one, their settings being the same in all),
its own executed notebooks and reports (`04_FIF_to_BIDS_run-02.html`) and its own row on
`index.html`. A per-run notebook needs its files from the same run (04 run-02 from 01 run-02), so a
failure in one run skips only that run's later notebooks. `Config.runs` in `bids_config.py` gives a
session without `runs:` as a single run with run `None`, so both cases go through the same code.
The shared empty room: the first run's 01 converts it (`CONVERT_EMPTYROOM`); every run's 04 writes
it with the bad channels of all runs (`OTHER_RUN_CANDIDATES`), so it comes out the same whichever
run writes it last. Behavioral logs: one set for the whole session is written once, by the first
run's 04, without a run label (`BEHAV_DIR` is None for the others, `BEHAV_PER_RUN` False); if every
run has `behav_files`, each run's 04 copies only its own, with the run label. Tested on a two-run
copy of the sample session (its task recording split at a part boundary).

Exit status: 0 = all chosen notebooks ran; 1 = one failed or was skipped; 2 = pre-flight
problems.

The notebooks run in the `python3` Jupyter kernel of the active environment. If the
pre-flight check says that kernel belongs to another environment, register this one
(`python -m ipykernel install --user --name pygers-meg`) and add `--kernel pygers-meg`.

## Checking a study's configuration

On scotty, in the `pygers-meg` environment, from pygers-meg's 01-explore-raw-files folder:

```bash
python bids-pipeline/bids_config.py /jukebox/<lab>/<study>/bids-config/subjects/sub-01.yaml
```

This checks only the configuration files (and that the .edf and DICOMs can be found); it's
quick and needs no other software. `bash run_bids-pipeline.sh <subject file> --check` runs the full
pre-flight check described above, which includes this one.

## How a notebook gets its settings

Each notebook has a `config_file = None` cell (tagged `parameters`). The pipeline
writes one settings file per run with a section for each notebook (`"01"` … `"06"`),
and papermill sets `config_file` to it. Each settings cell then ends with a line like

```python
EVENT_ID, DROP_UNMAPPED = from_config("EVENT_ID", "DROP_UNMAPPED")
```

which takes the values from that file. Run by hand, `config_file` stays `None` and
the line changes nothing.

## When you change a notebook

Some lines in the notebooks read a setting from the pipeline, e.g.
`EVENT_ID = from_config("EVENT_ID")`. If you add, rename or remove one of these settings,
three other places must change to match:

1. `bids_config.py`, function `notebook_settings()`: where the pipeline gets the value.
2. `bids_config.schema.yaml`: the rule the value must follow.
3. The template's YAML file (`templates/bids-config/...`): the setting itself, with its comment.

Then run the tests, from the 01-explore-raw-files folder. They compare the notebooks with
the template, so they fail if one of these was missed:

```bash
python bids-pipeline/tests/test_bids_config.py
python bids-pipeline/tests/test_run_pipeline.py
```

Changes that don't touch these settings (text, plots, fixes inside a cell) need nothing
else, but running the tests does no harm.

The pipeline runs each notebook by its exact file name, listed in `NOTEBOOK_FILES` at the top
of `bids_config.py`; other files next to them (`my_04.ipynb`, `04_FIF_to_BIDS_old.ipynb`, ...)
are ignored. If you rename a notebook, change its name there too.
