"""
LastFrameSave
-------------
Utility node that saves an incoming IMAGE tensor to the output directory as
`temp_last_frame.png`. If the file already exists, it is removed first to
ensure a clean overwrite. Returns the image unchanged for downstream use.
"""

import os
from typing import Any, Dict

import numpy as np
from PIL import Image

try:
    import torch
except Exception:  # pragma: no cover - ComfyUI env should have torch
    torch = None

try:
    import folder_paths
except Exception:
    folder_paths = None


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


class LastFrameSave:
    """
    Saves the provided image to temp_last_frame.png in the output directory.
    """

    @classmethod
    def INPUT_TYPES(cls) -> Dict[str, Dict[str, Any]]:
        return {"required": {"image": ("IMAGE",)}}

    RETURN_TYPES = ("IMAGE",)
    RETURN_NAMES = ("Image",)
    FUNCTION = "save"
    CATEGORY = "story/utility"

    def save(self, image):
        out_dir = _output_dir()
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, "temp_last_frame.png")
        try:
            if os.path.exists(path):
                os.remove(path)
        except Exception as exc:
            print(f"[LastFrameSave] failed to remove existing file: {exc}")

        if torch is None:
            print("[LastFrameSave] torch not available; cannot save image.")
            return (image,)

        try:
            # Expecting image shape [B, H, W, C] float 0..1
            arr = image[0].cpu().numpy()
            arr = (arr.clip(0, 1) * 255).astype(np.uint8)
            img = Image.fromarray(arr)
            img.save(path, format="PNG")
            print(f"[LastFrameSave] saved last frame to {path}")
        except Exception as exc:
            print(f"[LastFrameSave] failed to save image: {exc}")

        return (image,)


NODE_CLASS_MAPPINGS = {"LastFrameSave": LastFrameSave}
NODE_DISPLAY_NAME_MAPPINGS = {"LastFrameSave": "Last Frame Save"}
