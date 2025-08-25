from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.schemas.ml import (
    PredictionRequest, DowntimePrediction, MaintenancePrediction,
    TrainingRequest, TrainingResponse, ModelPerformance, ModelAnalysis
)
from app.services.ml_service import MLService
from typing import List

router = APIRouter()

@router.post("/predict/downtime", response_model=DowntimePrediction)
async def predict_downtime(request: PredictionRequest, db: Session = Depends(get_db)):
    """Predict machine downtime category and duration"""
    try:
        ml_service = MLService(db)
        
        # Make prediction
        prediction = ml_service.predict_downtime(
            machine_id=request.machine_id,
            current_features=request.features
        )
        
        # Handle errors from ML service
        if 'error' in prediction:
            raise HTTPException(status_code=500, detail=prediction['error'])
        
        return DowntimePrediction(
            predicted_category=prediction['predicted_category'],
            probability_scores=prediction['probability_scores'],
            predicted_duration=prediction.get('predicted_duration'),
            confidence=prediction['confidence']
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Prediction error: {str(e)}")

@router.post("/predict/maintenance", response_model=MaintenancePrediction)
async def predict_maintenance(machine_id: int, db: Session = Depends(get_db)):
    """Predict next maintenance requirements"""
    try:
        ml_service = MLService(db)
        
        # Make prediction
        prediction = ml_service.predict_maintenance(machine_id=machine_id)
        
        # Handle errors from ML service
        if 'error' in prediction:
            raise HTTPException(status_code=500, detail=prediction['error'])
        
        return MaintenancePrediction(
            next_maintenance_due=prediction['maintenance_due_date'],
            risk_level=prediction['risk_level'],
            recommended_actions=prediction['recommended_actions'],
            confidence=prediction['confidence']
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Maintenance prediction error: {str(e)}")

@router.post("/train", response_model=TrainingResponse)
async def trigger_model_training(request: TrainingRequest, db: Session = Depends(get_db)):
    """Trigger model training with new data"""
    try:
        ml_service = MLService(db)
        
        # Prepare training parameters
        training_params = {}
        if request.start_date:
            training_params['start_date'] = request.start_date
        if request.end_date:
            training_params['end_date'] = request.end_date
        if request.hyperparameters:
            training_params.update(request.hyperparameters)
        
        # Start training
        if request.model_type == "all":
            training_results = ml_service.train_models(**training_params)
        else:
            training_results = ml_service.retrain_model(request.model_type, **training_params)
        
        # Handle training errors
        if not training_results.get('success', False):
            raise HTTPException(status_code=500, detail=training_results.get('error', 'Training failed'))
        
        from datetime import datetime, timedelta
        
        return TrainingResponse(
            job_id=training_results.get('training_id', 'unknown'),
            status="completed",
            started_at=training_results.get('started_at', datetime.utcnow()),
            estimated_completion=training_results.get('completed_at', datetime.utcnow())
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Training error: {str(e)}")

@router.get("/models/performance", response_model=List[ModelPerformance])
async def get_model_performance(db: Session = Depends(get_db)):
    """Get performance metrics for all models"""
    try:
        ml_service = MLService(db)
        
        # Get performance data from ML service
        performance_data = ml_service.get_model_performance()
        
        # Convert to response format
        performance_list = []
        for model_data in performance_data:
            # Get historical metrics from database if available
            trainer = ml_service.trainer
            history = trainer.get_model_performance_history(model_data['model_name'])
            
            if history:
                latest = history[0]
                performance_list.append(ModelPerformance(
                    model_name=model_data['model_name'],
                    accuracy=latest['accuracy'],
                    precision=latest['precision'],
                    recall=latest['recall'],
                    f1_score=latest['f1_score'],
                    last_trained=latest['trained_at'],
                    training_samples=latest['training_samples']
                ))
            else:
                # Fallback for models without training history
                from datetime import datetime
                performance_list.append(ModelPerformance(
                    model_name=model_data['model_name'],
                    accuracy=0.0,
                    precision=0.0,
                    recall=0.0,
                    f1_score=0.0,
                    last_trained=datetime.utcnow(),
                    training_samples=0
                ))
        
        return performance_list
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Performance retrieval error: {str(e)}")

@router.get("/models/analysis/{model_type}", response_model=ModelAnalysis)
async def get_model_analysis(model_type: str, db: Session = Depends(get_db)):
    """Get detailed analysis for a specific model"""
    try:
        ml_service = MLService(db)
        
        # Get performance data
        performance_data = ml_service.get_model_performance()
        model_data = next((m for m in performance_data if m['model_name'] == model_type), None)
        
        if not model_data:
            raise HTTPException(status_code=404, detail=f"Model '{model_type}' not found")
        
        # Get feature importance
        feature_importance_dict = model_data.get('feature_importance', {})
        feature_importance_list = [
            FeatureImportance(feature_name=name, importance_score=score)
            for name, score in sorted(feature_importance_dict.items(), 
                                    key=lambda x: x[1], reverse=True)[:10]  # Top 10 features
        ]
        
        # Get historical performance
        trainer = ml_service.trainer
        history = trainer.get_model_performance_history(model_type)
        
        if history:
            latest = history[0]
            performance_metrics = ModelPerformance(
                model_name=model_type,
                accuracy=latest['accuracy'],
                precision=latest['precision'],
                recall=latest['recall'],
                f1_score=latest['f1_score'],
                last_trained=latest['trained_at'],
                training_samples=latest['training_samples']
            )
        else:
            from datetime import datetime
            performance_metrics = ModelPerformance(
                model_name=model_type,
                accuracy=0.0,
                precision=0.0,
                recall=0.0,
                f1_score=0.0,
                last_trained=datetime.utcnow(),
                training_samples=0
            )
        
        # Simple data drift calculation (placeholder)
        data_drift_score = 0.05 if model_data['is_trained'] else 0.0
        
        from app.schemas.ml import FeatureImportance
        return ModelAnalysis(
            model_type=model_type,
            feature_importance=feature_importance_list,
            performance_metrics=performance_metrics,
            data_drift_score=data_drift_score
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Model analysis error: {str(e)}")

@router.get("/training/status/{job_id}")
async def get_training_status(job_id: str, db: Session = Depends(get_db)):
    """Get status of a training job"""
    try:
        # TODO: Implement training status check
        return {
            "job_id": job_id,
            "status": "completed",
            "progress": 100,
            "message": "Model training completed successfully"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Status check error: {str(e)}")