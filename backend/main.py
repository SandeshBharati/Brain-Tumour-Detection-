"""API routes."""

import uuid
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

import config
import db_models
import predictor
from auth_routes import router as auth_router
from database import get_db
from schemas import PredictionResponse

load_dotenv()

UPLOAD_DIR = Path(__file__).resolve().parent / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png"}

# Tables are created and changed by Alembic migrations, not here:
#   cd backend && ..\venv\Scripts\alembic upgrade head
app = FastAPI(title="Brain Tumor Detection API")

# Explicit origins only: browsers refuse credentialed requests with a "*" origin.
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_credentials=True,  # needed for the HttpOnly auth cookies
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "X-CSRF-Token"],
)

app.include_router(auth_router)

app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/predict", response_model=PredictionResponse)
async def predict(file: UploadFile = File(...), db: Session = Depends(get_db)):
    extension = Path(file.filename or "").suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Only JPG and PNG images are allowed.")

    stored_filename = f"{uuid.uuid4().hex}{extension}"
    saved_path = UPLOAD_DIR / stored_filename
    saved_path.write_bytes(await file.read())

    try:
        result = predictor.predict(saved_path)
    except Exception as exc:
        saved_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=f"Could not process image: {exc}") from exc

    record = db_models.Prediction(
        original_filename=file.filename,
        stored_filename=stored_filename,
        **result,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@app.get("/predictions", response_model=list[PredictionResponse])
def list_predictions(limit: int = 50, db: Session = Depends(get_db)):
    return (
        db.query(db_models.Prediction)
        .order_by(db_models.Prediction.created_at.desc())
        .limit(limit)
        .all()
    )


@app.get("/predictions/{prediction_id}", response_model=PredictionResponse)
def get_prediction(prediction_id: int, db: Session = Depends(get_db)):
    record = db.get(db_models.Prediction, prediction_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Prediction not found.")
    return record
