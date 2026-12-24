"""API response formats (Pydantic)."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class PredictionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    patient_id: int | None = None
    user_id: int | None = None
    original_filename: str
    stored_filename: str
    predicted_class: str
    confidence: float
    probabilities: dict[str, float]
    created_at: datetime
