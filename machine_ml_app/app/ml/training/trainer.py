import pandas as pd
from typing import Dict, Any, Optional, List
from sqlalchemy.orm import Session
from datetime import datetime
import logging
import uuid

from app.ml.preprocessing.features import FeatureEngineer
from app.ml.preprocessing.data_cleaner import DataCleaner
from app.ml.models.downtime_classifier import DowntimeClassifier
from app.ml.models.maintenance_predictor import MaintenancePredictor
from app.models.database import ModelMetrics
from app.core.config import settings

logger = logging.getLogger(__name__)


class ModelTrainer:

    def __init__(self, db: Session):
        self.db = db
        self.feature_engineer = FeatureEngineer(db)
        self.data_cleaner = DataCleaner()

    def train_all_models(
        self, lookback_days: int = 30, min_samples: int = 100
    ) -> Dict[str, Any]:
        """Train all ML models with available data"""

        logger.info("Starting comprehensive model training")

        results = {
            "training_id": str(uuid.uuid4()),
            "started_at": datetime.utcnow(),
            "models_trained": [],
            "errors": [],
        }

        try:
            # Prepare training data
            logger.info("Preparing training data...")
            training_data = self.feature_engineer.prepare_training_data(lookback_days)

            if len(training_data) < min_samples:
                error_msg = f"Insufficient training data: {len(training_data)} samples (minimum {min_samples})"
                logger.error(error_msg)
                results["errors"].append(error_msg)
                return results

            # Clean the data
            logger.info("Cleaning training data...")
            training_data_clean = self.data_cleaner.clean_dataset(training_data)

            # Train downtime classifier
            try:
                logger.info("Training downtime classifier...")
                classifier_results = self.train_downtime_classifier(training_data_clean)
                results["models_trained"].append(
                    {"model_type": "downtime_classifier", "results": classifier_results}
                )
            except Exception as e:
                error_msg = f"Downtime classifier training failed: {str(e)}"
                logger.error(error_msg)
                results["errors"].append(error_msg)

            # Train maintenance predictor
            try:
                logger.info("Training maintenance predictor...")
                predictor_results = self.train_maintenance_predictor(
                    training_data_clean
                )
                results["models_trained"].append(
                    {
                        "model_type": "maintenance_predictor",
                        "results": predictor_results,
                    }
                )
            except Exception as e:
                error_msg = f"Maintenance predictor training failed: {str(e)}"
                logger.error(error_msg)
                results["errors"].append(error_msg)

            results["completed_at"] = datetime.utcnow()
            results["success"] = len(results["models_trained"]) > 0

            logger.info(
                f"Model training completed. Trained {len(results['models_trained'])} models"
            )

        except Exception as e:
            error_msg = f"Training pipeline failed: {str(e)}"
            logger.error(error_msg)
            results["errors"].append(error_msg)
            results["success"] = False

        return results

    def train_downtime_classifier(self, training_data: pd.DataFrame) -> Dict[str, Any]:
        """Train the downtime classification model"""

        # Filter data for classification
        classification_data = training_data[
            training_data["target_primary_category"].notna()
        ]

        if len(classification_data) < 50:
            raise ValueError(
                f"Insufficient data for classification: {len(classification_data)} samples"
            )

        # Initialize classifier
        classifier = DowntimeClassifier(model_path=settings.MODEL_PATH)

        # Train model
        training_results = classifier.train(
            classification_data, test_size=0.2, hyperparameter_tuning=True
        )

        # Save model metrics to database
        self._save_model_metrics(
            model_name="downtime_classifier",
            model_type="classification",
            metrics=training_results,
        )

        return training_results

    def train_maintenance_predictor(
        self, training_data: pd.DataFrame
    ) -> Dict[str, Any]:
        """Train the maintenance prediction model"""

        # Initialize predictor
        predictor = MaintenancePredictor(model_path=settings.MODEL_PATH)

        # Train model
        training_results = predictor.train(
            training_data, test_size=0.2, hyperparameter_tuning=True
        )

        # Save model metrics to database
        self._save_model_metrics(
            model_name="maintenance_predictor",
            model_type="regression",
            metrics=training_results,
        )

        return training_results

    def retrain_model(self, model_type: str, **kwargs) -> Dict[str, Any]:
        """Retrain a specific model"""

        logger.info(f"Retraining {model_type} model")

        # Prepare training data
        lookback_days = kwargs.get("lookback_days", 30)
        training_data = self.feature_engineer.prepare_training_data(lookback_days)
        training_data_clean = self.data_cleaner.clean_dataset(training_data)

        if model_type == "downtime_classifier":
            return self.train_downtime_classifier(training_data_clean)
        elif model_type == "maintenance_predictor":
            return self.train_maintenance_predictor(training_data_clean)
        else:
            raise ValueError(f"Unknown model type: {model_type}")

    def _save_model_metrics(
        self, model_name: str, model_type: str, metrics: Dict[str, Any]
    ) -> None:
        """Save model training metrics to database"""

        try:
            # Deactivate previous models of same type
            self.db.query(ModelMetrics).filter(
                ModelMetrics.model_name == model_name
            ).update({"is_active": 0})

            # Extract metrics based on model type
            if model_type == "classification":
                accuracy = metrics.get("accuracy", 0)
                precision = (
                    metrics.get("classification_report", {})
                    .get("weighted avg", {})
                    .get("precision", 0)
                )
                recall = (
                    metrics.get("classification_report", {})
                    .get("weighted avg", {})
                    .get("recall", 0)
                )
                f1_score = (
                    metrics.get("classification_report", {})
                    .get("weighted avg", {})
                    .get("f1-score", 0)
                )
            else:  # regression
                # For regression, use R² as accuracy and other metrics as available
                accuracy = metrics.get("r2_score", 0)
                precision = 1.0 - (
                    metrics.get("mae", 1) / max(metrics.get("mae", 1) + 1, 1)
                )  # Normalized MAE
                recall = accuracy  # Use R² for both
                f1_score = accuracy

            # Create new model metrics record
            model_metrics = ModelMetrics(
                model_name=model_name,
                model_type=model_type,
                version=datetime.utcnow().strftime("%Y%m%d_%H%M%S"),
                accuracy=accuracy,
                precision=precision,
                recall=recall,
                f1_score=f1_score,
                training_samples=metrics.get("training_samples", 0),
                training_duration=None,  # TODO: Track training time
                hyperparameters=str(metrics.get("hyperparameters", {})),
                trained_at=datetime.utcnow(),
                is_active=1,
            )

            self.db.add(model_metrics)
            self.db.commit()

            logger.info(f"Saved metrics for {model_name} model")

        except Exception as e:
            logger.error(f"Failed to save model metrics: {str(e)}")
            self.db.rollback()

    def get_training_status(self, training_id: str) -> Dict[str, Any]:
        """Get status of a training job"""

        # This is a simple implementation
        # In production, you might use a job queue like Celery
        return {
            "training_id": training_id,
            "status": "completed",
            "progress": 100,
            "message": "Training completed successfully",
        }

    def validate_training_data(self, training_data: pd.DataFrame) -> Dict[str, Any]:
        """Validate training data quality"""

        validation_results = {
            "is_valid": True,
            "warnings": [],
            "errors": [],
            "data_quality": {},
        }

        # Basic checks
        if len(training_data) < 10:
            validation_results["errors"].append(
                "Insufficient data: less than 10 samples"
            )
            validation_results["is_valid"] = False

        # Check for required columns
        required_columns = ["target_primary_category", "total_downtime_mean"]
        missing_columns = [
            col for col in required_columns if col not in training_data.columns
        ]
        if missing_columns:
            validation_results["errors"].append(
                f"Missing required columns: {missing_columns}"
            )
            validation_results["is_valid"] = False

        # Check data quality
        validation_results["data_quality"] = self.data_cleaner.get_data_quality_report(
            training_data
        )

        # Check for class imbalance in classification target
        if "target_primary_category" in training_data.columns:
            class_counts = training_data["target_primary_category"].value_counts()
            min_class_count = class_counts.min()
            max_class_count = class_counts.max()

            if min_class_count < 5:
                validation_results["warnings"].append(
                    "Some classes have very few samples (< 5)"
                )

            if max_class_count / min_class_count > 10:
                validation_results["warnings"].append(
                    "Significant class imbalance detected"
                )

        return validation_results

    def get_model_performance_history(self, model_name: str) -> List[Dict[str, Any]]:
        """Get historical performance metrics for a model"""

        metrics = (
            self.db.query(ModelMetrics)
            .filter(ModelMetrics.model_name == model_name)
            .order_by(ModelMetrics.trained_at.desc())
            .limit(10)
            .all()
        )

        history = []
        for metric in metrics:
            history.append(
                {
                    "version": metric.version,
                    "trained_at": metric.trained_at,
                    "accuracy": metric.accuracy,
                    "precision": metric.precision,
                    "recall": metric.recall,
                    "f1_score": metric.f1_score,
                    "training_samples": metric.training_samples,
                    "is_active": bool(metric.is_active),
                }
            )

        return history
