import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";
import { ComfyDialog, $el } from "../../scripts/ui.js";

const CHOOSER_CLASS = "VPImageChooser";
const EVENT_CHOOSE = "vp-image-choose";
const EVENT_KEEP = "vp-image-keep-selection";
const MESSAGE_URL = "/vp/image_chooser_message";

function previewFormatParam() {
    try {
        return app.getPreviewFormatParam ? app.getPreviewFormatParam() : "";
    } catch {
        return "";
    }
}

function buildImageUrl(image) {
    const filename = encodeURIComponent(image?.filename ?? "");
    const type = encodeURIComponent(image?.type ?? "temp");
    const subfolder = encodeURIComponent(image?.subfolder ?? "");
    return `/view?filename=${filename}&type=${type}&subfolder=${subfolder}${previewFormatParam()}`;
}

async function postSelection(nodeId, action, selected = []) {
    await api.fetchApi(MESSAGE_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
            node_id: String(nodeId),
            selected,
            action,
        }),
    });
}

function showImagesOnNode(node, urls) {
    node.imgs = [];
    for (const urlInfo of urls || []) {
        const img = new Image();
        img.onload = () => app.graph.setDirtyCanvas(true, true);
        img.src = buildImageUrl(urlInfo);
        node.imgs.push(img);
    }
    node.setSizeForImage?.();
    node.setDirtyCanvas?.(true, true);
}

class VPChooserDialog extends ComfyDialog {
    constructor() {
        super();
        this.node = null;
        this.selected = new Set();
        this.sent = false;
    }

    toggle(index, element) {
        if (this.selected.has(index)) {
            this.selected.delete(index);
            element.style.border = "3px solid transparent";
        } else {
            this.selected.add(index);
            element.style.border = "3px solid #4ade80";
        }
    }

    showChooser(node, urls) {
        this.node = node;
        this.selected = new Set();
        this.sent = false;

        const images = (urls || []).map((urlInfo, index) => {
            const img = $el("img", {
                src: buildImageUrl(urlInfo),
                style: {
                    width: "100%",
                    display: "block",
                    cursor: "pointer",
                    borderRadius: "8px",
                    border: "3px solid transparent",
                    boxSizing: "border-box",
                    background: "#111827",
                },
                onclick: () => this.toggle(index, img),
            });

            return $el("div", {
                style: {
                    background: "#0f172a",
                    padding: "8px",
                    borderRadius: "10px",
                },
            }, [img]);
        });

        const content = $el("div", {
            style: {
                minWidth: "min(1000px, 90vw)",
                maxWidth: "90vw",
            },
        }, [
            $el("h3", {
                textContent: "Choose images to continue",
                style: {
                    margin: "0 0 12px 0",
                },
            }),
            $el("div", {
                style: {
                    display: "grid",
                    gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
                    gap: "12px",
                },
            }, images),
        ]);

        super.show(content);
    }

    createButtons() {
        return [
            $el("button", {
                type: "button",
                textContent: "Continue",
                onclick: async () => {
                    if (!this.node || this.selected.size === 0) {
                        return;
                    }
                    this.sent = true;
                    await postSelection(this.node.id, "select", [...this.selected]);
                    super.close();
                },
            }),
            $el("button", {
                type: "button",
                textContent: "Cancel",
                onclick: async () => {
                    if (this.node) {
                        this.sent = true;
                        await postSelection(this.node.id, "cancel");
                    }
                    super.close();
                },
            }),
        ];
    }

    close() {
        if (!this.sent && this.node) {
            postSelection(this.node.id, "cancel").catch(() => {});
        }
        super.close();
    }
}

const chooserDialog = new VPChooserDialog();

function displayPreviewImages(event) {
    const node = app.graph._nodes_by_id[event.detail.id];
    if (!node) {
        console.warn(`[VPImageChooser] Missing node ${event.detail.id}`);
        return;
    }

    const urls = event.detail.urls || [];
    showImagesOnNode(node, urls);
    chooserDialog.showChooser(node, urls);
}

function applyKeptSelection(event) {
    const node = app.graph._nodes_by_id[event.detail.id];
    if (!node) {
        return;
    }
    node.setDirtyCanvas?.(true, true);
}

app.registerExtension({
    name: "story.vpImageChooser",
    setup() {
        api.addEventListener(EVENT_CHOOSE, displayPreviewImages);
        api.addEventListener(EVENT_KEEP, applyKeptSelection);
    },

    async nodeCreated(node) {
        if (node.comfyClass !== CHOOSER_CLASS) {
            return;
        }

        node.setProperty("values", []);
    },
});
