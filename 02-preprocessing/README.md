# 02-preprocessing

Notebooks for preprocessing the BIDS datasets made in `01-explore-raw-files/`.
Unlike the notebooks in `01-explore-raw-files/`, these are **not** run by the pipeline: run them one at a time,
in order, by hand. The numbers here start again at 01, so the text always says which folder a notebook is in.

Each notebook reads the output of the one before it and saves its own result in a separate folder under
`derivatives/`. None of them changes the original BIDS data.

| Notebook | What it does | Reads | Saves |
|---|---|---|---|
| [`01_Explore_Data_and_Sensor_Quality.ipynb`](01_Explore_Data_and_Sensor_Quality.ipynb) | A first look at the recording and a check of every OPM sensor; records the bad channels with reasons | `derivatives/eyesync` (`proc-eyesync`) | `derivatives/sensorqc` |
| [`02_Downsample_Filter.ipynb`](02_Downsample_Filter.ipynb) | Band-pass filters (and optionally notch-filters) and downsamples the task recording and the empty room | `derivatives/eyesync` | `derivatives/filtered` (`proc-filt`) |
| [`03_Noise_Reduction.ipynb`](03_Noise_Reduction.ipynb) | Reduces environmental noise with reference regression, HFC, or both | `derivatives/filtered` | `derivatives/denoised` (`proc-denoise`) |
| [`04_Artifact_Detection.ipynb`](04_Artifact_Detection.ipynb) | Labels blinks, saccades, muscle bursts, jumps and other bad segments, and saves a surrogate eye channel (`sEOG`) | `derivatives/denoised` | `derivatives/annotated` (`proc-annot`) |

Notebook 04 only adds labels (MNE annotations); it does not change the data. Its input label is a setting, so it
can also be run on `proc-filt` when no noise reduction was done.

## Not yet in the numbered sequence

These notebooks are in the folder, but their step numbers have not been assigned yet:

- `TBD1_FreeSurfer_recon-all.ipynb`: surface reconstructions and BEM/scalp surfaces.
- `TBD2_Coreg_and_Forward.ipynb`: coregistration, surface and volume source spaces, and forward solutions.

## Bad channels

Settle the bad channels before noise reduction. Notebook 01 records them. If you find another bad channel in
notebook 04, it stops and tells you the line to add to `EXTRA_BAD_CHANNELS` in notebook 03. Then re-run 03 and 04.

## Other files

- `osl_gesd.py` holds the few outlier-detection functions that notebook 04 copies from
  [osl-ephys](https://osl-ephys.readthedocs.io/); `LICENSE-osl-ephys.txt` is their license. osl-ephys itself does
  not need to be installed.

## Your own copy

As in the top-level README, make a personal copy and work in that instead of the original, for example:

```bash
cp 04_Artifact_Detection.ipynb my_04_Artifact_Detection.ipynb
```

Git ignores files starting with `my_`, so your outputs and notes never get in the way of `git pull`.
