"""
Initialization for custom nodes in this package.
Exports StorySceneSwitch for ComfyUI discovery.
"""

from .story_scene_switch import StorySceneSwitch  # noqa: F401
from .last_frame_save import LastFrameSave  # noqa: F401
from .whole_video import WholeVideo  # noqa: F401
from .vp_image_chooser import VPImageChooser  # noqa: F401
from .prompt_traveling import PromptTraveling  # noqa: F401
from .resolution_selector import ResolutionSelectorWithUpload  # noqa: F401

WEB_DIRECTORY = "web"

NODE_CLASS_MAPPINGS = {
    "StorySceneSwitch": StorySceneSwitch,
    "LastFrameSave": LastFrameSave,
    "WholeVideo": WholeVideo,
    "VPImageChooser": VPImageChooser,
    "PromptTraveling": PromptTraveling,
    "Vace Resolution Wizard": ResolutionSelectorWithUpload,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "StorySceneSwitch": "Story Scene Switch",
    "LastFrameSave": "Last Frame Save",
    "WholeVideo": "Whole Video",
    "VPImageChooser": "VP Image Chooser",
    "PromptTraveling": "Prompt Traveling",
    "Vace Resolution Wizard": "Vace Resolution Wizard",
}

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS", "WEB_DIRECTORY"]
