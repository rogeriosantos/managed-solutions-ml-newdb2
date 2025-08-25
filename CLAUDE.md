# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Development Commands

### Environment Setup
```bash
# Create virtual environment
python -m venv venv
venv\Scripts\activate  # Windows
source venv/bin/activate  # Linux/Mac

# Install dependencies
pip install -r requirements.txt
```

### Running the Application
```bash
# Development server
cd machine_ml_app
uvicorn app.main:app --reload

# Production server
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

### Docker Operations
```bash
cd machine_ml_app

# Build and run with Docker Compose (recommended)
docker-compose up -d

# Build individual container
docker build -t machine-ml-api .

# Run individual container
docker run -p 8000:8000 machine-ml-api
```

### Database Operations
```bash
# Run database migrations
cd machine_ml_app
alembic upgrade head

# Create new migration
alembic revision --autogenerate -m "description"

# Downgrade migration
alembic downgrade -1
```

### Testing
```bash
# Run tests
cd machine_ml_app
pytest

# Run tests with coverage
pytest --cov=app
```

### Machine Learning Operations
```bash
# Train models manually
cd machine_ml_app
python -m app.ml.training.trainer

# Test railway database connection
python test_railway_connection.py
```

## Architecture Overview

### Core Structure
This is a FastAPI-based machine learning application for analyzing CIMCO machine downtime data. The application follows a layered architecture:

- **API Layer** (`app/api/v1/`): RESTful endpoints organized by domain (data, ML, analytics, railway)
- **Service Layer** (`app/services/`): Business logic including ML service and data synchronization
- **Model Layer** (`app/models/`): SQLAlchemy database models and schemas
- **ML Pipeline** (`app/ml/`): Complete machine learning stack with models, preprocessing, and training

### Database Architecture
- **Local SQLite**: Primary application database (`machine_data.db`) for ML features and predictions
- **Railway MySQL**: External CIMCO data source for machine operational data
- **Dual Database Pattern**: Data sync service pulls from Railway MySQL and transforms for local analytics

### ML Pipeline Components
- **Feature Engineering** (`app/ml/preprocessing/`): Data cleaning and feature extraction from raw machine data
- **Models** (`app/ml/models/`):
  - `DowntimeClassifier`: Random Forest for categorizing downtime types
  - `MaintenancePredictor`: Regression for maintenance scheduling
- **Training Pipeline** (`app/ml/training/`): Automated model training and evaluation
- **Model Persistence**: Models saved to `./models/` directory with timestamped filenames

### Key Patterns
- **Configuration Management**: Uses `pydantic-settings` with `.env` file support
- **Database Sessions**: Dependency injection pattern for SQLAlchemy sessions
- **Error Handling**: Comprehensive try-catch with logging throughout ML pipeline
- **Model Loading**: Automatic model discovery and loading from disk on service startup
- **Prediction Logging**: All predictions logged to database for audit and retraining

## Data Flow
1. Raw machine data enters via Railway MySQL database
2. Data sync service (`data_sync_service.py`) extracts and transforms data
3. Feature engineer creates ML-ready features from historical patterns
4. ML models provide predictions which are logged and exposed via API
5. Analytics endpoints aggregate results for dashboards and reporting

## Environment Configuration
Key environment variables in `.env`:
- `DATABASE_URL`: Local SQLite connection
- `RAILWAY_DB_*`: External database credentials
- `MODEL_PATH`: Directory for saved ML models (default: `./models`)
- `REDIS_URL`: Cache and background tasks
- `RETRAIN_INTERVAL_HOURS`: Automatic model retraining schedule

## API Documentation
- FastAPI automatic docs: http://localhost:8000/docs
- ReDoc documentation: http://localhost:8000/redoc
- Health check endpoint: http://localhost:8000/health