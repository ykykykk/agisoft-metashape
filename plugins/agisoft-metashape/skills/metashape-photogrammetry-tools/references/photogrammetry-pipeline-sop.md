# Metashape Photogrammetry Pipeline SOP & Thin MCP Guide

## Thin MCP vs Headless CLI Routing

- **Live GUI Inspection & Interactive Edits (`metashape` MCP, `thin_proxy`)**:
  Defaults to `METASHAPE_MCP_TOOL_PROFILE=thin` (**10 curated tools**):
  - Project & status: `list_chunks`, `get_processing_status`, `save_project`, `cancel_processing`
  - Execution & visual inspection: `execute_python` (preloads `Metashape`, `app`, `doc`, `chunk`; assign output to `result`), `capture_viewport`
  - Key pipeline controls: `set_gpu_config`, `get_alignment_stats`, `filter_tie_points`, `get_point_cloud_stats`
  - Set `METASHAPE_MCP_TOOL_PROFILE=full` (or `METASHAPE_MCP_EXTRA_TOOLS=tool1,tool2`) in `mcp_config.json` to restore all 113 upstream wrappers.

- **Multi-Hour Batch Pipelines (`metashape_cli.py`)**:
  For headless batch processing (`matchPhotos`, `buildDepthMaps`, `buildModel`, `buildOrthomosaic`) or running local `.py` files without risking long MCP stdio blocking:
  ```powershell
  # Detect Metashape executable
  C:\Users\22287\AppData\Local\metashape-mcp\.venv\Scripts\python.exe C:\Users\22287\AppData\Local\metashape-mcp\scripts\metashape_cli.py --detect

  # Headless batch run (-platform offscreen -r)
  C:\Users\22287\AppData\Local\metashape-mcp\.venv\Scripts\python.exe C:\Users\22287\AppData\Local\metashape-mcp\scripts\metashape_cli.py --script .\pipeline.py -- --input photos/

  # Push local script into an already-open Metashape GUI session (port 8765)
  C:\Users\22287\AppData\Local\metashape-mcp\.venv\Scripts\python.exe C:\Users\22287\AppData\Local\metashape-mcp\scripts\metashape_cli.py --live-exec .\inspect.py
  ```

## Domain Rules (Migrated from `metashape-mcp`)

1. **Keep Keypoints for Incremental Alignment**: Always pass `keep_keypoints=True` during `chunk.matchPhotos(...)` so later batches can cross-match against existing cameras.
2. **GPU/CPU Rule**:
   - Enable CPU alongside GPU (`set_gpu_config(cpu_enable=True)` / `Metashape.app.cpu_enable = True`) **only** during alignment (`matchPhotos`, `alignCameras`).
   - **Disable CPU** (`cpu_enable=False`) for all GPU-heavy stages (depth maps, point cloud, meshing, texturing), because CPU contention slows GPU stages.
3. **USGS Tie-Point Filtering Rule**:
   - Standard thresholds: Reconstruction Uncertainty `RU = 10`, Projection Accuracy `PA = 3`, Reprojection Error `RE = 0.3`.
   - **Never remove more than 50% of tie points in a single pass** (use the MCP tool `filter_tie_points`, which enforces the 50% safety cap automatically, or enforce the cap in script).
4. **Long-Running Operations**:
   - Inside MCP, `execute_python` and heavy tools block until completion (proxy timeout is 24h); do not poll in tight loops. Save explicitly only when authorized (`save_project`).
