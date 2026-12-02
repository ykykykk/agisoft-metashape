---
name: metashape-photogrammetry-tools
description: Preserve and adapt the bundled Agisoft Metashape scripts for camera calibration, masking, photo selection, and COLMAP or Gaussian Splatting export. Use when a user specifically wants to inspect or use these local scripts with a live Metashape project.
---

# Metashape Photogrammetry Tools

The scripts are preserved source material, not pre-validated commands. Inspect the
active document, target chunk, application version, and output path before adapting
or running one. Do not run a script merely to explain it.

## Script library

| Need | Script | Scope and boundary |
|---|---|---|
| Apply EXIF variant focal-length parameters to regular cameras | [camera_convert.py](scripts/metashape/camera_convert.py) | Registers a Metashape menu item and is pinned to Metashape 2.1. |
| Save masked camera imagery | [apply_mask.py](scripts/metashape/apply_mask.py) | Iterates enabled cameras with masks and writes masked_<camera>.jpg in the current working directory. |
| Disable cameras absent from a file list | [disable.py](scripts/metashape/disable.py) | Uses a historical hard-coded list path and currently references os.path without importing os; inspect and repair it before use. |
| Export an aligned chunk to COLMAP for Gaussian Splatting | [export_for_gaussian_splatting.py](scripts/gaussian-splatting/export_for_gaussian_splatting.py) | Metashape 2.1 GUI export with selectable output folder. |
| Export COLMAP plus matching binary masks | [export_for_gaussian_splatting_mask.py](scripts/gaussian-splatting/export_for_gaussian_splatting_mask.py) | Metashape 2.1 GUI export that creates matching images and masks folders. |

## Live MCP & Headless CLI

- Live Metashape GUI sessions run through `thin_proxy` (`METASHAPE_MCP_TOOL_PROFILE=thin`,
  10 curated tools including `execute_python`, `capture_viewport`, `filter_tie_points`,
  `set_gpu_config`, and `save_project`).
- Multi-hour pipelines should run via `metashape_cli.py` (`--script` headless or
  `--live-exec` against port `8765`).
- Read [photogrammetry-pipeline-sop.md](references/photogrammetry-pipeline-sop.md)
  before running alignment, tie-point filtering, or GPU/CPU configuration changes.

## Safe adaptation

- The camera-calibration and both exporter scripts reject any Metashape major/minor
  version other than 2.1. Treat that as a compatibility boundary, not as evidence
  that they work in the current application.
- Both exporters can remove existing images, masks, and sparse output directories
  after an in-app confirmation. Require an explicit output directory and deletion
  authority before executing them.
- Preserve the existing project, cameras, masks, and source photos unless the user
  explicitly asks to alter them. The scripts are intended for a live Metashape
  session; they do not authorize saving the project.
