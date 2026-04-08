"""
WholeVideo
----------
Maintains an evolving `Infinite_Video.mp4` by appending new frames.

Strategy
- First Scene:
    * If `Infinite_Video.mp4` exists, archive it as `Definitive_Infinite_Video_XXX.mp4`
      (XXX = next available number).
    * Output only the new frames (wait_for images) for VHS_VideoCombine to build a fresh `Infinite_Video.mp4`.
- Further Generations:
    * Load frames from existing `Infinite_Video.mp4` (if any), delete that file,
      append the new frames, and output the combined batch for VHS_VideoCombine.

Inputs
- scene_mode (STRING, forceInput): from Story Scene Switch `SceneMode`.
- wait_for (IMAGE, required): frames from VAE Decode destined to VHS_VideoCombine.

Outputs
- Images (IMAGE): batch of frames to feed VHS_VideoCombine (float 0..1, [B,H,W,3]).
- count (INT): total frames in the batch.
"""

import glob
import os
import re
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

try:
    import torch
except Exception:  # pragma: no cover - ComfyUI env should have torch
    torch = None

try:
    import imageio.v2 as imageio
except Exception:
    imageio = None

try:
    import folder_paths
except Exception:
    folder_paths = None


INFINITE_PATTERN = "Infinite_Video*.mp4"
ARCHIVE_PREFIX = "Definitive_Infinite_Video_"


def _output_dir() -> str:
    if folder_paths and hasattr(folder_paths, "get_output_directory"):
        try:
            path = folder_paths.get_output_directory()
            if path and os.path.isdir(path):
                return path
        except Exception:
            pass
    if os.path.isdir("/output"):
        return "/output"
    return os.path.join(os.getcwd(), "output")


def _next_archive_name(out_dir: str) -> str:
    existing = glob.glob(os.path.join(out_dir, f"{ARCHIVE_PREFIX}*.mp4"))
    suffixes = []
    for p in existing:
        m = re.search(r"_(\d+)\.mp4$", os.path.basename(p))
        if m:
            suffixes.append(int(m.group(1)))
    nxt = max(suffixes) + 1 if suffixes else 1
    return os.path.join(out_dir, f"{ARCHIVE_PREFIX}{nxt:03d}.mp4")


def _find_latest_infinite(out_dir: str) -> Optional[str]:
    candidates = glob.glob(os.path.join(out_dir, INFINITE_PATTERN))
    if not candidates:
        return None
    candidates.sort(key=lambda p: os.path.getmtime(p), reverse=True)
    latest = candidates[0]
    print(f"[WholeVideo] latest infinite video: {latest}")
    return latest


def _load_frames_from_video(path: str) -> Optional["torch.Tensor"]:
    if imageio is None or torch is None:
        print("[WholeVideo] imageio/torch not available; cannot extract frames.")
        return None
    try:
        reader = imageio.get_reader(path, format="mp4")
        frames = []
        for frame in reader:
            arr = np.asarray(frame).astype(np.float32) / 255.0
            frames.append(torch.from_numpy(arr))
        reader.close()
        if not frames:
            print(f"[WholeVideo] no frames in {path}")
            return None
        batch = torch.stack(frames, dim=0)
        print(f"[WholeVideo] loaded {batch.shape[0]} frames from {path}")
        return batch
    except Exception as exc:
        print(f"[WholeVideo] failed to read {path}: {exc}")
        return None


class WholeVideo:
    """
    Concatenate QWEN videos or delete them on restart.
    """

    @classmethod
    def INPUT_TYPES(cls) -> Dict[str, Dict[str, Any]]:
        return {
            "optional": {
                "scene_mode": (
                    "STRING",
                    {"default": "", "forceInput": True},
                ),
                "wait_for": ("IMAGE", {"forceInput": True}),
            },
        }

    RETURN_TYPES = ("IMAGE", "INT")
    RETURN_NAMES = ("Images", "count")
    FUNCTION = "run"
    CATEGORY = "story/utility"

    def run(self, scene_mode: str = "", wait_for=None) -> Tuple[str, int]:
        out_dir = _output_dir()
        input_frames = wait_for
        if input_frames is None:
            print("[WholeVideo] wait_for images missing; nothing to do.")
            return None, 0

        # ensure torch tensor
        if torch is None:
            print("[WholeVideo] torch not available; cannot operate.")
            return None, 0

        if scene_mode == "First Scene Generation":
            # Archive latest Infinite_Video*.mp4 if present
            infinite_path = _find_latest_infinite(out_dir)
            if infinite_path and os.path.exists(infinite_path):
                archive_path = _next_archive_name(out_dir)
                try:
                    os.rename(infinite_path, archive_path)
                    print(f"[WholeVideo] archived {infinite_path} -> {archive_path}")
                except Exception as exc:
                    print(f"[WholeVideo] could not archive {infinite_path}: {exc}")
            frames_out = input_frames
        else:
            # Further: load latest Infinite_Video* frames, delete file, append new
            infinite_path = _find_latest_infinite(out_dir)
            prev_frames = _load_frames_from_video(infinite_path) if infinite_path else None
            if infinite_path and os.path.exists(infinite_path):
                try:
                    os.remove(infinite_path)
                    print(f"[WholeVideo] removed old {infinite_path}")
                except Exception as exc:
                    print(f"[WholeVideo] failed to remove {infinite_path}: {exc}")
            if prev_frames is not None:
                try:
                    frames_out = torch.cat([prev_frames, input_frames], dim=0)
                except Exception as exc:
                    print(f"[WholeVideo] failed to concat frames: {exc}")
                    frames_out = input_frames
            else:
                frames_out = input_frames

        count = frames_out.shape[0] if hasattr(frames_out, "shape") else 0
        print(f"[WholeVideo] output frames: {count}")
        return frames_out, count


NODE_CLASS_MAPPINGS = {"WholeVideo": WholeVideo}
NODE_DISPLAY_NAME_MAPPINGS = {"WholeVideo": "Whole Video"}
