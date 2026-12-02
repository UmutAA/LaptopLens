from typing import Literal, List
import numpy as np
import pandas as pd
import joblib
from pydantic import BaseModel, ConfigDict, Field, field_validator, ValidationError
from scripts.feature_extractor import LaptopSpecs
from spec_parser import parse_cpu_spec, parse_gpu_spec,MISSING_STRINGS,MODEL_FEATURE_COLS

class PricingSpecs(BaseModel):
    """Required and validated laptop specifications for price evaluation."""
    model_config = ConfigDict(extra="forbid")

    brand: str
    cpu_model: str
    ram_gb: int = Field(ge=4, le=128)
    gpu_model: str
    vram_gb: int = Field(ge=1, le=32)
    storage_gb: int = Field(ge=64, le=16384)
    refresh_rate_hz: int = Field(ge=30, le=500)
    screen_size: float = Field(ge=10, le=20)
    os: Literal["Free", "Windows", "Linux", "Mac"]

    @field_validator("brand", "cpu_model", "gpu_model", mode="before")
    @classmethod
    def clean_non_empty_str(cls, v):
        if v is None or (isinstance(v, float) and np.isnan(v)):
            raise ValueError("Field cannot be empty (None/NaN).")
        if isinstance(v, str):
            cleaned = v.strip()
            if cleaned.lower() in MISSING_STRINGS:
                raise ValueError(f"Invalid string value: '{v}'")
            return cleaned
        return v

    @classmethod
    def from_llm_specs(cls, raw: LaptopSpecs) -> "PricingSpecs":
        fields = [
            "brand",
            "cpu_model",
            "ram_gb",
            "gpu_model",
            "vram_gb",
            "storage_gb",
            "refresh_rate_hz",
            "screen_size",
            "os",
        ]
        missing = [name for name in fields if getattr(raw, name) is None]
        if missing:
            raise ValueError(f"Missing fields required for pricing: {', '.join(missing)}")
        return cls(**{name: getattr(raw, name) for name in fields})

    def to_model_features(self) -> pd.DataFrame:
        cpu_info = parse_cpu_spec(self.cpu_model)
        gpu_info = parse_gpu_spec(self.gpu_model, self.vram_gb)

        if cpu_info["cpu_family"] is None or pd.isna(gpu_info["gpu_gen"]):
            raise ValueError(
                "Could not extract required technical features from CPU or GPU model "
                "(e.g., unrecognized CPU model or unsupported GPU such as RTX Pro)."
            )

        row = {
            "brand": self.brand,
            "ram_gb": float(self.ram_gb),
            "storage_gb": float(self.storage_gb),
            "screen_size": float(self.screen_size),
            "refresh_rate_hz": float(self.refresh_rate_hz),
            "gpu_model": self.gpu_model,
            "os": self.os,
        }
        return pd.DataFrame([[row[col] for col in MODEL_FEATURE_COLS]], columns=MODEL_FEATURE_COLS)



MODEL = joblib.load("../../models/lgbm_best.joblib")

def evaluate_price(actual_price: float, *specs, model, error_margin:List[float] | None = None) -> dict:
    if actual_price is None or isinstance(actual_price, bool) or np.isnan(actual_price) or actual_price <= 0:
        raise ValueError("Listing price (`actual_price`) must be greater than 0.")

    if len(specs) == 1 and isinstance(specs[0], PricingSpecs):
        validated_specs = specs[0]
    elif len(specs) == 1 and isinstance(specs[0], LaptopSpecs):
        validated_specs = PricingSpecs.from_llm_specs(specs[0])
    else:
        expected_fields = [
            "brand",
            "cpu_model",
            "ram_gb",
            "gpu_model",
            "vram_gb",
            "storage_gb",
            "refresh_rate_hz",
            "screen_size",
            "os",
        ]
        if len(specs) != len(expected_fields):
            raise ValueError(
                f"Expected {len(expected_fields)} spec values ({', '.join(expected_fields)}), "
                f"got {len(specs)}."
            )
        try:
            validated_specs = PricingSpecs(**dict(zip(expected_fields, specs)))
        except ValidationError as exc:
            raise ValueError(f"Invalid laptop specifications:\n{exc}")

    if error_margin is None:
        error_margin = [0.92237, 1.08416]

    features_df = validated_specs.to_model_features()
    pred_log_price = float(model.predict(features_df)[0])
    predicted_price = float(np.expm1(pred_log_price))

    lower_bound = predicted_price * error_margin[0]
    upper_bound = predicted_price * error_margin[1]

    if actual_price < lower_bound:
        status = "underpriced"
    elif actual_price > upper_bound:
        status = "overpriced"
    else:
        status = "fair"

    diff_amount = float(actual_price) - predicted_price
    diff_pct = (diff_amount / predicted_price) * 100.0

    return {
        "predicted_price": round(predicted_price, 2),
        "actual_price": round(float(actual_price), 2),
        "fair_range": (round(lower_bound, 2), round(upper_bound, 2)),
        "diff_amount": round(diff_amount, 2),
        "diff_pct": round(diff_pct, 2),
        "status": status
    }
