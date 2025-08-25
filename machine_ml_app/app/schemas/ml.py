from pydantic import BaseModel, Field
from typing import List, Dict, Optional, Any
from datetime import datetime


class PredictionRequest(BaseModel):
    machine_id: int
    current_job: Optional[str] = None
    operator_id: Optional[int] = None
    features: Dict[str, Any] = Field(..., description="Feature values for prediction")


class DowntimePrediction(BaseModel):
    predicted_category: str = Field(
        ..., description="Primary predicted downtime category"
    )
    probability_scores: Dict[str, float] = Field(
        ..., description="Probability for each category"
    )
    predicted_duration: Optional[int] = Field(
        None, description="Predicted duration in seconds"
    )
    confidence: float = Field(..., description="Prediction confidence score")
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class MaintenancePrediction(BaseModel):
    next_maintenance_due: datetime = Field(
        ..., description="Predicted next maintenance date"
    )
    risk_level: str = Field(..., description="Risk level: low, medium, high")
    recommended_actions: List[str] = Field(
        ..., description="Recommended maintenance actions"
    )
    confidence: float = Field(..., description="Prediction confidence score")


class ModelPerformance(BaseModel):
    model_config = {"protected_namespaces": ()}

    model_name: str
    accuracy: float
    precision: float
    recall: float
    f1_score: float
    last_trained: datetime
    training_samples: int


class TrainingRequest(BaseModel):
    model_config = {"protected_namespaces": ()}

    model_type: str = Field(..., description="Type of model to train")
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    hyperparameters: Optional[Dict[str, Any]] = None


class TrainingResponse(BaseModel):
    job_id: str = Field(..., description="Training job ID")
    status: str = Field(..., description="Training status")
    started_at: datetime
    estimated_completion: Optional[datetime] = None


class FeatureImportance(BaseModel):
    feature_name: str
    importance_score: float


class ModelAnalysis(BaseModel):
    model_config = {"protected_namespaces": ()}

    model_type: str
    feature_importance: List[FeatureImportance]
    performance_metrics: ModelPerformance
    data_drift_score: Optional[float] = None
