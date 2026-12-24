# Brain Tumor Detection

Classifies brain MRI images into **glioma**, **meningioma**, **notumor** or **pituitary** using a VGG16-based Keras model, with a FastAPI backend, PostgreSQL storage and a React frontend.

## Structure

```
backend/
  ml_models/        final_model.keras, meta.json
  uploads/          saved MRI images
  main.py           API routes
  predictor.py      loads the model, predicts
  database.py       PostgreSQL connection
  db_models.py      tables (SQLAlchemy)
  schemas.py        response format (Pydantic)
  requirements.txt
  .env / .env.example
frontend/           React (Vite) app
```

## Backend

1. Create a PostgreSQL database, e.g. `brain_tumor_db`.
2. Copy `backend/.env.example` to `backend/.env` and set `DATABASE_URL`.
3. Install and run:

```bash
cd backend
python -m venv venv
venv\Scripts\activate        # Windows (macOS/Linux: source venv/bin/activate)
pip install -r requirements.txt
uvicorn main:app --reload
```

The API runs at http://localhost:8000 (docs at `/docs`). Tables are created on startup.

Test the model alone from the command line:

```bash
python predictor.py path/to/image.jpg
```

### Endpoints

| Method | Path                  | Description                         |
|--------|-----------------------|-------------------------------------|
| GET    | `/health`             | Health check                        |
| POST   | `/predict`            | Upload an MRI image (`file` field)  |
| GET    | `/predictions`        | Recent predictions                  |
| GET    | `/predictions/{id}`   | One prediction                      |

## Frontend

```bash
cd frontend
npm install
npm run dev
```

Opens at http://localhost:5173. Set `VITE_API_URL` if the backend is not at `http://localhost:8000`.
