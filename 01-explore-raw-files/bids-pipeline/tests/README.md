# bids-pipeline/tests/

Automatic checks for the Pygers-MEG-to-BIDS pipeline's own code. Run them after you change
a notebook, the bids-config template or anything in `bids-pipeline/`, so mistakes show up here
in seconds instead of in a cluster job.

They never run a notebook, touch real data, or need Slurm, MNE or the containers: each test
builds a small fake study (a filled-in copy of the template and an empty raw folder tree)
in a temporary folder and checks what the pipeline makes of it.

## Running them

In the `pygers-meg` environment, from pygers-meg's `01-explore-raw-files` folder:

```bash
python bids-pipeline/tests/test_bids_config.py
python bids-pipeline/tests/test_run_pipeline.py
```

Each test prints `PASS`, or `FAIL` and what went wrong. (`python -m pytest bids-pipeline/tests`
also works, if pytest is installed.)

## test_bids_config.py: the notebooks, the template and bids_config.py agree

| Test | What it makes sure of |
|---|---|
| `test_names_match_the_notebooks` | Every setting a notebook reads with `from_config("...")` is provided by the configuration, and nothing extra, for every notebook. Fails if a setting was added to a notebook but not to `bids_config.notebook_settings()`, or the other way round. |
| `test_notebook_ids_match_their_keys` | Each notebook's `NOTEBOOK_ID` (the section it reads in the settings file) is its key in `NOTEBOOK_FILES`, e.g. `05-eye`. |
| `test_05_shorthand_in_steps` | A plain `05` in `steps:` turns on every `05-<device>` notebook (`05-eye` and `05-optitrack`); an explicit key such as `05-eye` wins; an older file with `"05": true` still loads and checks. |
| `test_steps_without_05_are_reported` | A `steps:` list without a 05 notebook is reported. |
| `test_values_match_the_notebook_examples` | The template's values are the same as the example values typed in the notebooks, apart from a few intended differences listed at the top of the file. |
| `test_template_lists_its_placeholders` | The template as shipped is reported as incomplete, and only because of its `EDIT ME` / `[yourpath]` placeholders and DAYSBACK. |
| `test_filled_template_is_complete` | With those filled in, the check passes and the .edf and DICOM files are found. |
| `test_mistakes_are_caught` | Typical mistakes are reported: a misspelled setting, `overwrite: maybe`, `subject: "sub-01"`, an event without a description, a sync name that isn't an event, an undescribed participant column, an unknown `{placeholder}`, a bad CHANGES date, sourcedata inside bids, a missing MRI container in a study with MRI. |
| `test_study_without_sessions` | With `sessions: false`, no setting or path contains `ses-`. |
| `test_sessions_must_match_the_study` | A subject file whose `session:` disagrees with the study's `sessions:` setting is reported. |
| `test_durations_and_extra_columns_are_optional` | A processing.yaml without `events.durations` and `events.extra_columns` is complete, and notebook 04 gets `{}` for both. |
| `test_optitrack_is_off_by_default` | `data.optitrack` is false in the template, and 05-optitrack still gets its settings (from `optitrack_sync:` and facility.yaml; the eye-sync folder and prefix are 05-eye's). A study file written before 05-optitrack existed loads with it off. |
| `test_optitrack_inputs_and_settings` | With `data.optitrack: true`, the `.csv` in `raw/optitrack/` is found (`"auto"`, or by name); two `.csv` files with `"auto"`, or a missing name, are reported with the files found. |
| `test_optitrack_mistakes_are_caught` | Reported: no `analog_inputs.optitrack_state` or no `optitrack_sync:` section while the OptiTrack is on, wrong values (`anchor`, `sync_use`, `sticker_min_r2`, `window_s`, `fif_input`, a non-boolean), and with `runs:` a run without `optitrack_csv_file`, `"auto"`, or one outside `runs:`. |
| `test_optitrack_runs` | With `runs:`, each run gets its own `.csv` (`null` = none) in its `OPTITRACK_CSV`. |
| `test_analog_inputs` | `analog_inputs: optitrack_state` is `None` for notebook 04 by default; the study file or a subject file can name the channel; a number instead of a name is reported. |
| `test_runs` | A session with `runs:` gets per-run settings (its recording, its .edf, file names with `run-NN`), and 03 and 06 get the same settings for every run. |
| `test_run_mistakes_are_caught` | `runs:` mistakes are reported: both `cmeg.task_prefix` and `runs:`, neither, a run listed twice, `edf_file: "auto"` or no `edf_file` in a run. |

## test_run_pipeline.py: the runner's decisions

| Test | What it makes sure of |
|---|---|
| `test_default_plan_runs_everything` | With every step on, every notebook whose data the study has is planned (05-optitrack only with `data.optitrack`). |
| `test_06_always_runs_and_04_alone_warns` | 06 is always added; choosing 04 without 05-eye doesn't add 05-eye but gives a warning. |
| `test_missing_data_skips_its_notebooks` | Without eye tracking or MRI (`data:` section), their notebooks are skipped. |
| `test_inputs_from_notebooks_that_dont_run_must_exist` | `--steps 04,05-eye` with no FIF files from 01 (and no files from 02, 03) stops the pre-flight check, which says which notebook to add. |
| `test_paths_without_sessions` | The files the runner checks between notebooks, and the Slurm job name, have no `ses-` in a study without sessions. |
| `test_notebooks_found_by_exact_name` | The notebooks are found by their exact names; copies with similar names (`04_FIF_to_BIDS_old.ipynb`) are ignored, and a missing notebook is reported with the similar names found. |
| `test_steps_option` | `--steps 4,5` becomes 04, 05-eye, 05-optitrack (05 is a shorthand for every 05-<device> notebook); `05-eye` and `05-optitrack` are accepted too; `07` is rejected. |
| `test_slurm_options` | The sbatch options come from `global-study.yaml` (time, memory, CPUs, partition), and the email options only when `mail_user` is set; bad email settings are reported. |
| `test_lock_is_exclusive_and_released` | While one job holds the lock on the BIDS dataset, a second can't take it; once released, it can. |
| `test_runs_plan` | With `runs:`, notebooks 01, 02, 04, 05-eye and 05-optitrack are planned once per run and 03 and 06 once; a run with `edf_file: null` skips its 02 and 05-eye. Without `runs:`, the plan has one unit per notebook. |
| `test_optitrack_plan_and_requirements` | 05-optitrack is skipped unless `data.optitrack`; it runs after 05-eye, needs 04's MEG file and `_events.tsv` (not 05-eye), and with `runs:` a run with `optitrack_csv_file: null` skips it. |
| `test_runs_preflight` | With `runs:`, each run's recording and files are checked, and the messages name the run. |
| `test_runs_behavioral_logs` | With `runs:`, one set of behavioral logs for the session goes to the first run's 04 only, without a run label; with `behav_files` in every run, each run's 04 gets its own pattern. A pattern that finds nothing, a file two runs' patterns pick, and `behav_files` in only some runs are reported. |
| `test_runs_main` | A whole run with fake notebooks: one settings file per run, each notebook gets its run's file, and a failed 01 run-02 skips only 04 run-02 and 05-eye run-02. |

## When a test fails

The message says what differs. Most often a notebook setting was added, renamed or removed
without updating `bids_config.notebook_settings()`, the schema and the template: see "When
you change a notebook" in `bids-pipeline/README.md`.
