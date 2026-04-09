"""
StorySceneSwitch
----------------
Pass-through node for story video generation with a scene switch.

Behaviors
- First Scene Generation:
    * Uses provided image input.
    * Deletes any temp_further_last_frame_XXX files in the output folder.
    * Uses provided prompt (with first-scene prefix).
- Further Generations:
    * Loads latest temp_further_last_frame_XXX image from output folder;
      falls back to provided image if loading fails.
    * Loads prompt from output/prompt_further.txt (ignores provided prompt)
      and adds further-scene prefix.

Logging is emitted to help diagnose path issues.
"""

import glob
import os
import re
from typing import Any, Dict, Optional, Tuple

import numpy as np
from PIL import Image

try:
    import imageio.v2 as imageio
except Exception:
    imageio = None

try:
    import torch
except Exception:  # pragma: no cover
    torch = None

try:
    import folder_paths
except Exception:
    folder_paths = None


TEMP_PATTERNS = [
    "temp_further_last_frame_*.png",
    "temp_further_last_frame_*.jpg",
    "temp_further_last_frame_*.jpeg",
    "temp_further_last_frame_*.webp",
]
LAST_FRAME_NAME = "temp_last_frame.png"
INFINITE_PATTERN = "Infinite_Video*.mp4"

# Prefixes are the only allowed additions; prompt body must remain unmodified.
FIRST_PREFIX = (
    "following the story, provide a prompt for the end frame of the scene. "
    "You will just provide the prompt, no explanation or whatever. "
)

FURTHER_PREFIX = (
    "Given the following story make up what happens next and provide a prompt "
    "for the end frame of the scene. You will just provide the prompt, no "
    "explanation or whatever. "
)

# Outfixes (suffixes) to reinforce instructions and enforce no overlaid text
COMMON_SUFFIX = (
    " Provide only the prompt text; do not add explanations, notes, banners, "
    "subtitles, watermarks, or any on-screen text."
)
FIRST_SUFFIX = COMMON_SUFFIX
FURTHER_SUFFIX = COMMON_SUFFIX


def _output_dir() -> str:
    """Resolve the ComfyUI output directory, falling back to common paths."""
    if folder_paths and hasattr(folder_paths, "get_output_directory"):
        try:
            path = folder_paths.get_output_directory()
            if path and os.path.isdir(path):
                print(f"[StorySceneSwitch] output dir via folder_paths: {path}")
                return path
        except Exception as exc:
            print(f"[StorySceneSwitch] folder_paths lookup failed: {exc}")
    if os.path.isdir("/output"):
        print("[StorySceneSwitch] output dir via /output")
        return "/output"
    fallback = os.path.join(os.getcwd(), "output")
    print(f"[StorySceneSwitch] output dir fallback: {fallback}")
    return fallback


def _cleanup_temp_files(out_dir: str) -> None:
    """Remove temp_further_last_frame_* files and fixed last-frame file; ignore errors."""
    for pattern in TEMP_PATTERNS:
        for path in glob.glob(os.path.join(out_dir, pattern)):
            try:
                os.remove(path)
                print(f"[StorySceneSwitch] deleted temp file: {path}")
            except Exception as exc:
                print(f"[StorySceneSwitch] cleanup skipped {path}: {exc}")
    fixed = os.path.join(out_dir, LAST_FRAME_NAME)
    if os.path.exists(fixed):
        try:
            os.remove(fixed)
            print(f"[StorySceneSwitch] deleted {fixed}")
        except Exception as exc:
            print(f"[StorySceneSwitch] cleanup skipped {fixed}: {exc}")


def _latest_temp_path(out_dir: str) -> Optional[str]:
    """Pick the fixed last-frame file if present, else the highest-suffix legacy file."""
    fixed = os.path.join(out_dir, LAST_FRAME_NAME)
    if os.path.exists(fixed):
        print(f"[StorySceneSwitch] using fixed last frame: {fixed}")
        return fixed

    candidates = []
    for pattern in TEMP_PATTERNS:
        candidates.extend(glob.glob(os.path.join(out_dir, pattern)))
    if not candidates:
        print(f"[StorySceneSwitch] no temp files in {out_dir}")
        return None

    def suffix_num(p: str) -> int:
        m = re.search(r"_(\d+)", os.path.basename(p))
        return int(m.group(1)) if m else -1

    candidates.sort(key=lambda p: (suffix_num(p), os.path.getmtime(p)), reverse=True)
    chosen = candidates[0]
    print(f"[StorySceneSwitch] selected temp file: {chosen}")
    return chosen


def _latest_infinite_video(out_dir: str) -> Optional[str]:
    """
    Return latest Infinite_Video*.mp4 preferring highest numeric suffix, then newest mtime.
    Handles files like Infinite_Video.mp4, Infinite_Video_00001_.mp4, etc.
    """
    candidates = glob.glob(os.path.join(out_dir, INFINITE_PATTERN))
    if not candidates:
        print("[StorySceneSwitch] no Infinite_Video*.mp4 found")
        return None

    def suffix_num(p: str) -> int:
        # Extract digits before optional trailing underscore and extension
        m = re.search(r"_(\d+)_?\.(mp4)$", os.path.basename(p), re.IGNORECASE)
        return int(m.group(1)) if m else -1

    candidates.sort(key=lambda p: (suffix_num(p), os.path.getmtime(p)), reverse=True)
    latest = candidates[0]
    print(f"[StorySceneSwitch] latest infinite video: {latest}")
    return latest


def _load_image_tensor(path: Optional[str]):
    """Load an image file into a ComfyUI IMAGE tensor. Returns None on failure."""
    if not path:
        return None
    if not torch:
        print("[StorySceneSwitch] torch not available; cannot load image tensor.")
        return None
    try:
        img = Image.open(path).convert("RGB")
        arr = np.array(img).astype(np.float32) / 255.0
        tensor = torch.from_numpy(arr)[None, ...]
        print(f"[StorySceneSwitch] loaded image tensor from {path}, shape {tensor.shape}")
        return tensor
    except Exception as exc:
        print(f"[StorySceneSwitch] failed to load {path}: {exc}")
        return None


def _load_last_frame_from_video(path: Optional[str]):
    """Load the last frame of a video file into IMAGE tensor, efficiently."""
    if not path:
        return None
    if imageio is None or torch is None:
        print("[StorySceneSwitch] imageio/torch not available; cannot load video frame.")
        return None
    try:
        reader = imageio.get_reader(path, format="ffmpeg")
        frame = None
        # Try direct indexing using metadata
        try:
            nframes = reader.count_frames() if hasattr(reader, "count_frames") else reader.get_length()
        except Exception:
            nframes = None
        if nframes and nframes > 0:
            try:
                frame = reader.get_data(nframes - 1)
            except Exception:
                frame = None
        if frame is None:
            # Fallback: iterate but keep only the last frame to save memory
            last = None
            for frm in reader:
                last = frm
            frame = last
        reader.close()
        if frame is None:
            print(f"[StorySceneSwitch] no frames in video {path}")
            return None
        arr = np.asarray(frame).astype(np.float32) / 255.0
        tensor = torch.from_numpy(arr)[None, ...]
        print(f"[StorySceneSwitch] loaded last frame from {path}, shape {tensor.shape}")
        return tensor
    except Exception as exc:
        print(f"[StorySceneSwitch] failed to read video {path}: {exc}")
        return None


def _load_further_prompt(out_dir: str) -> str:
    """Load prompt_further.txt from output directory; return empty string on failure."""
    path = os.path.join(out_dir, "prompt_further.txt")
    try:
        with open(path, "r", encoding="utf-8") as f:
            text = f.read().strip()
            print(f"[StorySceneSwitch] loaded prompt from {path}, length {len(text)}")
            return text
    except Exception as exc:
        print(f"[StorySceneSwitch] prompt_further.txt missing/unreadable: {exc}")
        return ""


def _extract_core_prompt(text: str) -> str:
    """
    Reduce verbose story blocks to the short prompt portion.
    - If 'Prompt:' appears, take the content after the last occurrence.
    - Else, take the last non-empty line.
    """
    if not text:
        return ""
    core = text
    if "Prompt:" in text:
        core = text.split("Prompt:")[-1]
    else:
        lines = [l.strip() for l in text.splitlines() if l.strip()]
        if lines:
            core = lines[-1]
    return core.strip()


class StorySceneSwitch:
    """Routes between first-scene and further-scene flows based on a switch."""

    @classmethod
    def INPUT_TYPES(cls) -> Dict[str, Dict[str, Any]]:
        return {
            "required": {
                "scene_mode": (["First Scene Generation", "Further Generations"],),
                "user_prompt": (["No", "Yes"],),
            },
            "optional": {
                "auto_generate": (["No", "Yes"], {"default": "No"}),
                "force_last_frame": (["No", "Yes"], {"default": "No"}),
                "image_input": ("IMAGE",),
                "last_frame_input": ("IMAGE",),
                "prompt": (
                    "STRING",
                    {"multiline": True, "default": "", "forceInput": True},
                ),
                "trigger": ("FLOAT", {"default": 0.0}),
            },
        }

    RETURN_TYPES = ("IMAGE", "STRING", "STRING", "IMAGE", "BOOLEAN", "BOOLEAN")
    RETURN_NAMES = ("Image", "Prompt", "SceneMode", "LastFrame", "ForceFlag", "AutoFlag")
    FUNCTION = "route"
    CATEGORY = "story/utility"

    def route(
        self,
        scene_mode: str,
        user_prompt: str,
        force_last_frame: str,
        auto_generate: str = "No",
        image_input=None,
        last_frame_input=None,
        prompt: str = "",
        trigger: float = 0.0,
    ) -> Tuple[Any, str]:
        out_dir = _output_dir()
        loaded_image = None
        effective_scene_mode = (
            "Further Generations" if auto_generate == "Yes" else scene_mode
        )

        # Auto-generate always behaves as Further Generations.
        # Image selection depends only on the effective scene mode.
        if effective_scene_mode == "First Scene Generation":
            _cleanup_temp_files(out_dir)
            if force_last_frame == "Yes":
                # Use provided first and last frames: image_input for main, last_frame_input for LastFrame output.
                selected_image = image_input if image_input is not None else last_frame_input
                image_from = "input_forced" if image_input is not None else "last_frame_input_forced"
            else:
                # Normal first-scene behavior
                if image_input is not None:
                    selected_image = image_input
                    image_from = "input"
                elif last_frame_input is not None:
                    selected_image = last_frame_input
                    image_from = "last_frame_input"
                else:
                    selected_image = None
                    image_from = "none"
        else:
            # Further:
            # If forcing last frame, allow optional last_frame_input override; otherwise use video last frame.
            if force_last_frame == "Yes" and last_frame_input is not None:
                selected_image = last_frame_input
                image_from = "last_frame_input_forced"
            else:
                image_from = "video"
                video_path = _latest_infinite_video(out_dir)
                loaded_image = _load_last_frame_from_video(video_path)
                if loaded_image is None:
                    print("[StorySceneSwitch] failed to load last frame from Infinite_Video; falling back to provided image_input")
                    image_from = "input"
                selected_image = loaded_image if loaded_image is not None else image_input
                if loaded_image is None:
                    print("[StorySceneSwitch] using provided image_input")

        # Prompt selection can be forced to first-scene style via user_prompt,
        # but auto-generate still forces further-generation behavior.
        use_first_prompt = (
            effective_scene_mode == "First Scene Generation" or user_prompt == "Yes"
        )
        if use_first_prompt:
            selected_prompt = prompt or ""
            prefix = FIRST_PREFIX
            suffix = FIRST_SUFFIX
        else:
            selected_prompt = _load_further_prompt(out_dir)
            prefix = FURTHER_PREFIX
            suffix = FURTHER_SUFFIX

        combined_prompt = f"{prefix}{selected_prompt}{suffix}".strip()
        print(
            f"[StorySceneSwitch] mode={effective_scene_mode}, image_from={image_from}, prompt_len={len(selected_prompt)}"
        )
        if force_last_frame == "Yes":
            # First Scene: emit provided last_frame_input if given, else image_input
            # Further Scene: emit provided last_frame_input if given, else selected_image (which should be last frame)
            if last_frame_input is not None:
                last_frame_out = last_frame_input
            else:
                last_frame_out = (
                    image_input
                    if effective_scene_mode == "First Scene Generation"
                    else selected_image
                )
        else:
            last_frame_out = None
        force_flag = True if force_last_frame == "Yes" else False
        auto_flag = True if auto_generate == "Yes" else False
        return (
            selected_image,
            combined_prompt,
            effective_scene_mode,
            last_frame_out,
            force_flag,
            auto_flag,
        )


NODE_CLASS_MAPPINGS = {"StorySceneSwitch": StorySceneSwitch}
NODE_DISPLAY_NAME_MAPPINGS = {"StorySceneSwitch": "Story Scene Switch"}
