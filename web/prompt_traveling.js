import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const NODE_CLASS = "PromptTraveling";
const EVENT_NAME = "prompt-traveling-update";
const WIDGET_NAME = "prompt_index";

function updatePromptIndex(event) {
    const node = app.graph?._nodes_by_id?.[event.detail.id];
    if (!node || node.comfyClass !== NODE_CLASS) {
        return;
    }

    const widget = node.widgets?.find((item) => item.name === WIDGET_NAME);
    if (!widget) {
        return;
    }

    widget.value = Number(event.detail.value) || 1;
    if (typeof widget.callback === "function") {
        widget.callback(widget.value);
    }
    node.setDirtyCanvas?.(true, true);
    app.graph?.setDirtyCanvas?.(true, true);
}

app.registerExtension({
    name: "story.promptTraveling",
    setup() {
        api.addEventListener(EVENT_NAME, updatePromptIndex);
    },
});
