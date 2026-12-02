import re
import numpy as np

MODEL_FEATURE_COLS = [
    "brand",
    "cpu_brand",
    "cpu_family",
    "cpu_tier",
    "cpu_series",
    "cpu_suffix",
    "ram_gb",
    "storage_gb",
    "screen_size",
    "refresh_rate_hz",
    "gpu_model",
    "gpu_variant",
    "gpu_gen",
    "gpu_tier",
    "gpu_ti",
    "vram_gb",
    "os",
]

CPU_PATTERNS = [
    ("Core Ultra", "Intel", r"ULTRA\s*([3579])\s*(\d{3})\s*([A-Z]*)"),
    ("Core i",     "Intel", r"\bI\s*([3579])\s*(\d{4,5})\s*([A-Z]*)"),
    ("Core",       "Intel", r"\bI\s*([3579])\s*(\d{3})(?!\d)\s*([A-Z]*)"),
    ("Core",       "Intel", r"\bCORE\s*([3579])\s*(\d{3})\s*([A-Z]*)"),
    ("Ryzen AI",   "AMD",   r"RYZEN\s*AI\s*([3579])\s*(\d{3})\s*([A-Z]*)"),
    ("Ryzen AI",   "AMD",   r"RYZEN\s*([3579])\s*AI\s*([3579]?\d{2})\s*([A-Z]*)"),
    ("Ryzen",      "AMD",   r"\bR(?:YZEN)?\s*([3579])\s*(\d{3,4})\s*([A-Z]*)"),
]

MISSING_STRINGS = {"", "nan", "none", "null", "n/a", "na", "-"}

def parse_cpu_spec(raw: str) -> dict:
    empty = {
        "cpu_brand": None,
        "cpu_family": None,
        "cpu_tier": np.nan,
        "cpu_series": np.nan,
        "cpu_suffix": None,
    }
    if raw is None or (isinstance(raw, float) and np.isnan(raw)):
        return empty

    s = str(raw).upper().replace("-", " ")
    for family, brand, pattern in CPU_PATTERNS:
        m = re.search(pattern, s)
        if m:
            tier, number, suffix = m.groups()
            if "PLUS" in s:
                suffix = f"{suffix} PLUS".strip()
            series = int(number[:2]) if family == "Core i" else int(number[0])
            return {
                "cpu_brand": brand,
                "cpu_family": family,
                "cpu_tier": int(tier),
                "cpu_series": series,
                "cpu_suffix": suffix or "NONE",
            }
    return empty


def parse_gpu_spec(gpu_model: str, vram_gb: float) -> dict:
    fixed_vram = (
        16.0
        if (str(gpu_model).strip() == "RTX 5080" and float(vram_gb) != 16.0)
        else float(vram_gb)
    )
    gpu_variant = f"{str(gpu_model).strip()} {int(fixed_vram)}GB"

    match = re.match(r"^(?:RTX|GTX)\s(\d{2})(\d{2})(\s+Ti)?$", str(gpu_model).strip())
    if match:
        gen_str, tier_str, ti_str = match.groups()
        return {
            "vram_gb": fixed_vram,
            "gpu_variant": gpu_variant,
            "gpu_gen": float(gen_str),
            "gpu_tier": float(tier_str),
            "gpu_ti": int(bool(ti_str)),
        }

    return {
        "vram_gb": fixed_vram,
        "gpu_variant": gpu_variant,
        "gpu_gen": np.nan,
        "gpu_tier": np.nan,
        "gpu_ti": 0,
    }
