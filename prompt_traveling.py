"""
PromptTraveling
---------------
Cycles through up to 20 prompts, one prompt per line.

Visible behavior:
- a visible slider shows the prompt index that will be used on the next run
- each run outputs the prompt for the current index
- after the run, the slider is incremented by 1 and wraps to 1

This node is forced to execute every queue so the counter can advance even
when the text input has not changed.
"""

from typing import Any, Dict, List

try:
    from server import PromptServer
except Exception:  # pragma: no cover
    PromptServer = None


def _normalize_lines(prompts_text: str) -> List[str]:
    lines = [line.strip() for line in (prompts_text or "").splitlines()]
    lines = [line for line in lines if line]
    return lines[:20]


class PromptTraveling:
    @classmethod
    def INPUT_TYPES(cls) -> Dict[str, Dict[str, Any]]:
        return {
            "required": {
                "prompts": (
                    "STRING",
                    {
                        "multiline": True,
                        "default": "",
                        "placeholder": "One prompt per line, up to 20 lines.",
                    },
                ),
                "prompt_index": (
                    "INT",
                    {"default": 1, "min": 1, "max": 20, "step": 1},
                ),
            },
            "hidden": {
                "my_unique_id": "UNIQUE_ID",
            },
        }

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("Prompt",)
    FUNCTION = "travel"
    CATEGORY = "story/utility"

    @classmethod
    def IS_CHANGED(cls, **kwargs):
        # Force execution every time so the counter can advance on each queue.
        return float("nan")

    def travel(self, prompts: str, prompt_index: int, my_unique_id=None):
        lines = _normalize_lines(prompts)
        if not lines:
            self._send_next_index(my_unique_id, 1)
            print("[PromptTraveling] no prompt lines found")
            return ("",)

        count = len(lines)
        current_index = ((int(prompt_index) - 1) % count) + 1
        next_index = current_index + 1
        if next_index > count:
            next_index = 1

        selected_prompt = lines[current_index - 1]
        self._send_next_index(my_unique_id, next_index)
        print(
            f"[PromptTraveling] count={count}, current_index={current_index}, next_index={next_index}"
        )
        return (selected_prompt,)

    def _send_next_index(self, my_unique_id, next_index: int) -> None:
        if PromptServer is None or not hasattr(PromptServer, "instance"):
            return
        if not my_unique_id:
            return

        node_id = my_unique_id[0] if isinstance(my_unique_id, list) else my_unique_id
        node_id = str(node_id)
        if "." in node_id:
            node_id = node_id.split(".")[-1]

        try:
            PromptServer.instance.send_sync(
                "prompt-traveling-update",
                {"id": node_id, "value": int(next_index)},
            )
        except Exception as exc:
            print(f"[PromptTraveling] failed to send widget update: {exc}")


NODE_CLASS_MAPPINGS = {"PromptTraveling": PromptTraveling}
NODE_DISPLAY_NAME_MAPPINGS = {"PromptTraveling": "Prompt Traveling"}
