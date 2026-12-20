"""ComfyUI graphs: Wan 2.1 VACE 1.3B for video, Z-Image Turbo for reference stills.

VACE takes a control video (here the greybox depth pass) and an optional
reference image, and writes a new video that follows the control's layout and
motion. Settings follow ComfyUI's VACE example: shift 8, 20 steps, CFG 6, uni_pc.
"""
from pathlib import Path

COMFY_MODELS = Path.home() / "Projects/Coding/ComfyUI/models"
FILES = {
    "diffusion_models": ["wan2.1_vace_1.3B_fp16.safetensors"],
    "text_encoders": ["umt5_xxl_fp8_e4m3fn_scaled.safetensors"],
    "vae": ["wan_2.1_vae.safetensors"],
}
NEGATIVE = ("blurry, low quality, jpeg artifacts, static, frozen, subtitles, watermark, text, "
            "deformed, extra limbs, flicker, cartoon, grey untextured shapes")
OUT = "14"


def missing_files():
    return [f"{d}/{f}" for d, fs in FILES.items() for f in fs if not (COMFY_MODELS / d / f).is_file()]


def vace(prompt, seed, frames, width=848, height=480, control=None, reference=None,
         strength=1.0, steps=20, cfg=6.0, prefix="previz/vace"):
    g = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": FILES["diffusion_models"][0], "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": FILES["text_encoders"][0], "type": "wan"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": FILES["vae"][0]}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": prompt}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": NEGATIVE}},
        "6": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["1", 0], "shift": 8.0}},
        "10": {"class_type": "WanVaceToVideo", "inputs": {
            "positive": ["4", 0], "negative": ["5", 0], "vae": ["3", 0], "width": width, "height": height,
            "length": frames, "batch_size": 1, "strength": strength}},
        "11": {"class_type": "KSampler", "inputs": {
            "model": ["6", 0], "seed": seed, "steps": steps, "cfg": cfg, "sampler_name": "uni_pc",
            "scheduler": "simple", "positive": ["10", 0], "negative": ["10", 1], "latent_image": ["10", 2],
            "denoise": 1.0}},
        "12": {"class_type": "TrimVideoLatent", "inputs": {"samples": ["11", 0], "trim_amount": ["10", 3]}},
        "13": {"class_type": "VAEDecode", "inputs": {"samples": ["12", 0], "vae": ["3", 0]}},
        OUT: {"class_type": "SaveImage", "inputs": {"images": ["13", 0], "filename_prefix": prefix}},
    }
    if control:
        g["7"] = {"class_type": "LoadVideo", "inputs": {"file": control}}
        g["8"] = {"class_type": "GetVideoComponents", "inputs": {"video": ["7", 0]}}
        g["10"]["inputs"]["control_video"] = ["8", 0]
    if reference:
        g["9"] = {"class_type": "LoadImage", "inputs": {"image": reference}}
        g["10"]["inputs"]["reference_image"] = ["9", 0]
    return g


def zimage(prompt, seed, width=1280, height=720, prefix="previz/ref"):
    return {
        "1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": "z_image_turbo-Q6_K.gguf"}},
        "2": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["1", 0], "shift": 3}},
        "3": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen_3_4b_fp8_mixed.safetensors", "type": "lumina2"}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["3", 0], "text": prompt}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["3", 0], "text": "blurry, ugly, bad"}},
        "6": {"class_type": "EmptySD3LatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}},
        "7": {"class_type": "KSampler", "inputs": {
            "model": ["2", 0], "positive": ["4", 0], "negative": ["5", 0], "latent_image": ["6", 0],
            "seed": seed, "steps": 9, "cfg": 1, "sampler_name": "euler", "scheduler": "simple", "denoise": 1}},
        "8": {"class_type": "VAELoader", "inputs": {"vae_name": "ae.safetensors"}},
        "9": {"class_type": "VAEDecode", "inputs": {"samples": ["7", 0], "vae": ["8", 0]}},
        "10": {"class_type": "SaveImage", "inputs": {"images": ["9", 0], "filename_prefix": prefix}},
    }
