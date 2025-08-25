# CIMCO Machine Learning API

A FastAPI-based machine learning application for analyzing machine downtime data from CIMCO AS software. This application provides predictive maintenance capabilities, efficiency analysis, and real-time monitoring.

## Features

- **Data Ingestion**: REST APIs for uploading machine data and downtime records
- **Machine Learning**: Predictive models for downtime classification and maintenance scheduling
- **Analytics**: Real-time efficiency metrics, trends analysis, and reporting
- **Monitoring**: Performance tracking, alerting, and model management

## Quick Start

### Using Docker Compose (Recommended)

1. Clone the repository
2. Copy environment file: `cp .env.example .env`
3. Start services: `docker-compose up -d`
4. Access API documentation: http://localhost:8000/docs

### Manual Setup

1. Create virtual environment:
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

3. Set environment variables:
   ```bash
   cp .env.example .env
   # Edit .env file with your configuration
   ```

4. Run the application:
   ```bash
   uvicorn app.main:app --reload
   ```

## API Endpoints

### Data Management
- `POST /api/v1/data/machines/` - Create machine record
- `POST /api/v1/data/downtime/` - Upload downtime data
- `POST /api/v1/data/downtime/batch/` - Batch upload from CSV

### Machine Learning
- `POST /api/v1/ml/predict/downtime` - Predict downtime category
- `POST /api/v1/ml/predict/maintenance` - Predict maintenance needs
- `POST /api/v1/ml/train` - Trigger model training

### Analytics
- `GET /api/v1/analytics/efficiency/{machine_id}` - Machine efficiency metrics
- `GET /api/v1/analytics/trends/downtime` - Downtime trends analysis
- `GET /api/v1/analytics/kpi/dashboard` - Dashboard KPIs

## Data Format

The application expects downtime data with the following columns:
- SetupTime
- WaitingSetupTime  
- NotFeedingTime
- AdjustmentTime
- DressingTime
- ToolingTime
- EngineeringTime
- MaintenanceTime
- BuyInTime
- BreakShiftChangeTime
- IdleTime

## Development

### Running Tests
```bash
pytest
```

### Database Migrations
```bash
alembic upgrade head
```

### Model Training
```bash
python -m app.ml.training.train_models
```

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make changes and add tests
4. Submit a pull request

## License

[Add your license information here]