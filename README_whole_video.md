# Whole Video (ComfyUI Custom Node)

Maintains an evolving `Infinite_Video*.mp4` (handles suffixed filenames created by VHS_VideoCombine) by appending new frames.

Strategy
- First Scene: if a file matching `Infinite_Video*.mp4` exists, archive the latest one as `Definitive_Infinite_Video_XXX.mp4` (next number). Output only the new frames (`wait_for`) for VHS_VideoCombine to build a fresh `Infinite_Video.mp4` (or suffixed).
- Further Generations: load frames from the latest `Infinite_Video*.mp4` (if any), delete that file, append new frames (`wait_for`), and output the combined batch for VHS_VideoCombine.

Inputs
- `scene_mode` (STRING, forceInput): from Story Scene Switch `SceneMode` output.
- `wait_for` (IMAGE, required): frames from VAE Decode destined to VHS_VideoCombine.

Outputs
- `Images` (IMAGE): batch of frames to feed VHS_VideoCombine (float 0..1, [B,H,W,3]).
- `count` (INT): total frames in the batch.

Notes
- Requires torch and imageio to read existing `Infinite_Video*.mp4`. If unavailable, the node returns no frames.
- The node does not write video files; VHS_VideoCombine should write `Infinite_Video.mp4`/`Infinite_Video_XXXX.mp4` using the returned frames.
