import torch
import torch.nn.functional as F
from PIL import Image
import numpy as np

class ResolutionSelectorWithUpload:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "image": ("IMAGE",),
                "AUTO": ("BOOLEAN", {"default": True}),  # NEW
                "format": (["Square", "16/9", "Vertical"], {"default": "16/9"}),
                "crop_instead_of_pad": ("BOOLEAN", {"default": True}),
                "Draft": ("BOOLEAN", {"default": False}),
            }
        }

    RETURN_TYPES = ("INT", "INT", "IMAGE")
    RETURN_NAMES = ("Width", "Height", "Resized_Image")
    FUNCTION = "resize_image"
    CATEGORY = "Custom/Utils"

    def get_target_size(self, format, draft=False):
        # VRAM-friendly optimized dimensions (multiples of 16)
        if format == "Square":
            w, h = 720, 720
        elif format == "16/9":
            w, h = 960, 544
        elif format == "Vertical":
            w, h = 544, 720
        else:
            raise ValueError(f"Unknown format: {format}")

        if draft:
            w //= 2
            h //= 2
        return w, h

    def tensor_to_pil(self, image):
        # Accepts [B, C, H, W], [C, H, W], [B, H, W], [H, W], or numpy arrays
        if isinstance(image, torch.Tensor):
            image = image.detach().cpu()
            if image.ndim == 4:
                image = image[0]
            if image.ndim == 3:
                if image.shape[0] == 1:
                    # Grayscale: [1, H, W] -> [H, W]
                    image = image[0]
                elif image.shape[0] == 3:
                    # RGB: [3, H, W] -> [H, W, 3]
                    image = image.permute(1, 2, 0)
            image = image.numpy()

        if image.ndim == 2:
            # Grayscale
            image = (image * 255).clip(0, 255).astype(np.uint8)
            return Image.fromarray(image, mode="L")
        elif image.ndim == 3 and image.shape[2] == 3:
            # RGB
            image = (image * 255).clip(0, 255).astype(np.uint8)
            return Image.fromarray(image, mode="RGB")
        else:
            raise ValueError(f"Unsupported image shape for PIL conversion: {image.shape}")

    def pil_to_tensor(self, pil_img):
        arr = np.array(pil_img).astype(np.float32) / 255.0
        if arr.ndim == 2:
            arr = np.stack([arr] * 3, axis=-1)  # grayscale to RGB
        tensor = torch.from_numpy(arr).permute(2, 0, 1).unsqueeze(0)  # [1, 3, H, W]
        return tensor

    def infer_format_from_size(self, w: int, h: int) -> str:
        """
        Déduit le format à partir du ratio w/h.
        - proche de 1 => Square
        - w>h => 16/9 (paysage)
        - h>w => Vertical (portrait)
        """
        if h <= 0:
            return "16/9"

        ratio = w / h
        # bande "square" tolérante
        if 0.90 <= ratio <= 1.10:
            return "Square"
        return "16/9" if ratio > 1.10 else "Vertical"

    def resize_image(self, image, AUTO, format, crop_instead_of_pad, Draft):
        print("DEBUG: Input image shape to resize_image:", getattr(image, "shape", None))

        # Convert to PIL for processing
        pil_img = self.tensor_to_pil(image)
        orig_w, orig_h = pil_img.size

        # AUTO: override format
        if AUTO:
            auto_format = self.infer_format_from_size(orig_w, orig_h)
            print(f"DEBUG: AUTO enabled -> inferred format = {auto_format} (orig {orig_w}x{orig_h})")
            format = auto_format
        else:
            print(f"DEBUG: AUTO disabled -> using selected format = {format}")

        target_w, target_h = self.get_target_size(format, Draft)

        # Resize and crop/pad
        if crop_instead_of_pad:
            # Scale so the image fills the target, then crop
            scale = max(target_w / orig_w, target_h / orig_h)
            resize_w = int(round(orig_w * scale))
            resize_h = int(round(orig_h * scale))
            pil_resized = pil_img.resize((resize_w, resize_h), Image.LANCZOS)
            left = (resize_w - target_w) // 2
            top = (resize_h - target_h) // 2
            pil_final = pil_resized.crop((left, top, left + target_w, top + target_h))
        else:
            # Scale so the image fits inside the target, then pad
            scale = min(target_w / orig_w, target_h / orig_h)
            resize_w = int(round(orig_w * scale))
            resize_h = int(round(orig_h * scale))
            pil_resized = pil_img.resize((resize_w, resize_h), Image.LANCZOS)
            new_img = Image.new("RGB", (target_w, target_h), (0, 0, 0))
            left = (target_w - resize_w) // 2
            top = (target_h - resize_h) // 2
            new_img.paste(pil_resized, (left, top))
            pil_final = new_img

        # Convert back to tensor [1, 3, H, W], float32, [0,1]
        output = self.pil_to_tensor(pil_final)
        output = output.clamp(0.0, 1.0).to(torch.float32)
        if output.shape[1] != 3:
            output = output.repeat(1, 3, 1, 1)
        output = output[:, :3, :, :]  # Ensure only 3 channels

        # Convert [1, 3, H, W] -> [1, H, W, 3] for ComfyUI compatibility
        output = output.permute(0, 2, 3, 1).contiguous()
        width = output.shape[2]
        height = output.shape[1]
        return (width, height, output)


NODE_CLASS_MAPPINGS = {
    "Vace Resolution Wizard": ResolutionSelectorWithUpload,
}