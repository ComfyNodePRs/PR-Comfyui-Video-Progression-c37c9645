"""
VP Image Chooser
----------------
Standalone image chooser with a local frontend extension.
Features:
- Optional auto_pick: when True, pick a random image without UI.
- Otherwise, saves previews and waits for user selection via WebSocket.
"""

import random
import torch
import torch.nn.functional as F
from comfy import model_management as mm
from threading import Event
from nodes import PreviewImage
from server import PromptServer
from aiohttp import web


# Minimal chooser state and endpoint
class ChooserCancelled(Exception):
    pass


def get_chooser_cache():
    if not hasattr(PromptServer.instance, "_vp_chooser_node"):
        PromptServer.instance._vp_chooser_node = {}
    return PromptServer.instance._vp_chooser_node


def cleanup_session_data(node_id):
    node_data = get_chooser_cache()
    if node_id in node_data:
        session_keys = ["event", "selected", "images", "total_count", "cancelled"]
        for key in session_keys:
            node_data[node_id].pop(key, None)


def wait_for_chooser(id, images, mode, period=0.1):
    try:
        node_data = get_chooser_cache()
        images = [images[i:i + 1, ...] for i in range(images.shape[0])]
        if mode == "Keep Last Selection":
            if id in node_data and "last_selection" in node_data[id]:
                last_selection = node_data[id]["last_selection"]
                if last_selection and len(last_selection) > 0:
                    valid_indices = [idx for idx in last_selection if 0 <= idx < len(images)]
                    if valid_indices:
                        try:
                            PromptServer.instance.send_sync(
                                "vp-image-keep-selection",
                                {"id": id, "selected": valid_indices},
                            )
                        except Exception:
                            pass
                        cleanup_session_data(id)
                        selected_images = [images[idx] for idx in valid_indices]
                        images_cat = torch.cat(selected_images, dim=0)
                        return {"result": (images_cat,)}

        if id in node_data:
            del node_data[id]

        event = Event()
        node_data[id] = {
            "event": event,
            "images": images,
            "selected": None,
            "total_count": len(images),
            "cancelled": False,
        }

        import time

        while id in node_data:
            node_info = node_data[id]
            if node_info.get("cancelled", False):
                cleanup_session_data(id)
                raise ChooserCancelled("Manual selection cancelled")

            if "selected" in node_info and node_info["selected"] is not None:
                break

            time.sleep(period)

        if id in node_data:
            node_info = node_data[id]
            selected_indices = node_info.get("selected")

            if selected_indices is not None and len(selected_indices) > 0:
                valid_indices = [idx for idx in selected_indices if 0 <= idx < len(images)]
                if valid_indices:
                    selected_images = [images[idx] for idx in valid_indices]
                    node_data[id]["last_selection"] = valid_indices
                    cleanup_session_data(id)
                    selected_images = torch.cat(selected_images, dim=0)
                    return {"result": (selected_images,)}
                else:
                    cleanup_session_data(id)
                    return {"result": (images[0] if len(images) > 0 else None,)}
            else:
                cleanup_session_data(id)
                return {"result": (images[0] if len(images) > 0 else None,)}
        else:
            return {"result": (images[0] if len(images) > 0 else None,)}

    except ChooserCancelled:
        raise mm.InterruptProcessingException()
    except Exception:
        node_data = get_chooser_cache()
        if id in node_data:
            cleanup_session_data(id)
        return {"result": (images[0] if len(images) > 0 else None,)}


# WS endpoint
@PromptServer.instance.routes.post("/vp/image_chooser_message")
async def handle_vp_image_selection(request):
    try:
        data = await request.json()
        node_id = data.get("node_id")
        selected = data.get("selected", [])
        action = data.get("action")

        node_data = get_chooser_cache()

        if node_id not in node_data:
            return web.json_response({"code": -1, "error": "Node data does not exist"})

        node_info = node_data[node_id]
        if "total_count" not in node_info:
            return web.json_response({"code": -1, "error": "The node has been processed"})

        if action == "cancel":
            node_info["cancelled"] = True
            node_info["selected"] = []
        elif action == "select" and isinstance(selected, list):
            valid_indices = [idx for idx in selected if isinstance(idx, int) and 0 <= idx < node_info["total_count"]]
            if valid_indices:
                node_info["selected"] = valid_indices
                node_info["cancelled"] = False
            else:
                return web.json_response({"code": -1, "error": "Invalid Selection Index"})
        else:
            return web.json_response({"code": -1, "error": "Invalid operation"})

        node_info["event"].set()
        return web.json_response({"code": 1})

    except Exception:
        return web.json_response({"code": -1, "message": "Request Failed"})


class VPImageChooser(PreviewImage):
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "mode": (["Always Pause", "Keep Last Selection"], {"default": "Always Pause"}),
                "preview_rescale": ("FLOAT", {"default": 1.0, "min": 0.05, "max": 1.0, "step": 0.05}),
            },
            "optional": {
                "images": ("IMAGE",),
                "auto_pick": ("BOOLEAN", {"default": False}),
            },
            "hidden": {"prompt": "PROMPT", "my_unique_id": "UNIQUE_ID", "extra_pnginfo": "EXTRA_PNGINFO"},
        }

    RETURN_TYPES = ("IMAGE",)
    RETURN_NAMES = ("image",)
    FUNCTION = "chooser"
    OUTPUT_NODE = True
    INPUT_IS_LIST = True
    CATEGORY = "story/utility"

    last_ic = {}

    @classmethod
    def IS_CHANGED(cls, my_unique_id, **kwargs):
        return cls.last_ic.get(my_unique_id[0], True)

    def chooser(self, prompt=None, my_unique_id=None, extra_pnginfo=None, **kwargs):
        uid = my_unique_id[0]
        uid = uid.split(".")[-1] if "." in uid else uid

        if kwargs.get("images") is None:
            return (torch.zeros(1, 1, 1, 3),)

        images_in = torch.cat(kwargs.pop("images"))
        for x in kwargs:
            kwargs[x] = kwargs[x][0]
        auto_pick = kwargs.pop("auto_pick", False)

        try:
            pnginfo = extra_pnginfo[0]
        except Exception:
            pnginfo = None

        preview_rescale = kwargs.pop("preview_rescale", 1.0)
        if preview_rescale < 1.0:
            b, h, w, c = images_in.shape
            nh, nw = int(h * preview_rescale), int(w * preview_rescale)
            images_preview = (
                F.interpolate(images_in.permute(0, 3, 1, 2), size=(nh, nw), mode="bilinear")
                .permute(0, 2, 3, 1)
            )
        else:
            images_preview = images_in

        result = self.save_images(images=images_preview, prompt=prompt, extra_pnginfo=pnginfo)
        if "ui" in result and "images" in result["ui"]:
            images = result["ui"]["images"]
        else:
            images = []

        if auto_pick:
            idx = random.randint(0, images_in.shape[0] - 1)
            picked = images_in[idx : idx + 1]
            return (picked,)

        try:
            PromptServer.instance.send_sync("vp-image-choose", {"id": uid, "urls": images})
        except Exception:
            pass

        mode = kwargs.pop("mode", "Always Pause")
        return wait_for_chooser(uid, images_in, mode)


NODE_CLASS_MAPPINGS = {"VPImageChooser": VPImageChooser}
NODE_DISPLAY_NAME_MAPPINGS = {"VPImageChooser": "VP Image Chooser"}
