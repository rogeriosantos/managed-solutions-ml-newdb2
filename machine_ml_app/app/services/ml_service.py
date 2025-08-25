from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session
from datetime import datetime
import logging
import os

from app.ml.models.downtime_classifier import DowntimeClassifier
from app.ml.models.maintenance_predictor import MaintenancePredictor
from app.ml.preprocessing.features import FeatureEngineer
from app.ml.training.trainer import ModelTrainer
from app.models.database import PredictionLog
from app.core.config import settings

logger = logging.getLogger(__name__)

class MLService:
    
    def __init__(self, db: Session):
        self.db = db
        self.feature_engineer = FeatureEngineer(db)
        self.trainer = ModelTrainer(db)
        
        # Model instances
        self._downtime_classifier = None
        self._maintenance_predictor = None
        
        # Load models on initialization
        self._load_models()
    
    def _load_models(self):
        """Load trained models from disk"""
        
        try:
            # Load downtime classifier
            self._downtime_classifier = DowntimeClassifier(model_path=settings.MODEL_PATH)
            classifier_files = [f for f in os.listdir(settings.MODEL_PATH) 
                              if f.startswith('downtime_classifier') and f.endswith('.pkl')]
            
            if classifier_files:
                latest_classifier = sorted(classifier_files)[-1]
                if self._downtime_classifier.load_model(latest_classifier):
                    logger.info(f"Loaded downtime classifier: {latest_classifier}")
                else:
                    logger.warning("Failed to load downtime classifier")
            else:
                logger.info("No trained downtime classifier found")
            
            # Load maintenance predictor
            self._maintenance_predictor = MaintenancePredictor(model_path=settings.MODEL_PATH)
            predictor_files = [f for f in os.listdir(settings.MODEL_PATH)
                             if f.startswith('maintenance_predictor') and f.endswith('.pkl')]
            
            if predictor_files:
                latest_predictor = sorted(predictor_files)[-1]
                if self._maintenance_predictor.load_model(latest_predictor):
                    logger.info(f"Loaded maintenance predictor: {latest_predictor}")
                else:
                    logger.warning("Failed to load maintenance predictor")
            else:
                logger.info("No trained maintenance predictor found")
                
        except Exception as e:
            logger.error(f"Error loading models: {str(e)}")
    
    def predict_downtime(self, machine_id: int, 
                        current_features: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Predict downtime category and duration for a machine"""
        
        try:
            # Extract features if not provided
            if current_features is None:
                current_features = self.feature_engineer.extract_features_from_records(
                    machine_id, lookback_days=30
                )
            
            # Check if classifier is available
            if not self._downtime_classifier or not self._downtime_classifier.is_trained:
                return {
                    'error': 'Downtime classifier not available',
                    'predicted_category': 'unknown',
                    'probability_scores': {},
                    'confidence': 0.0,
                    'predicted_duration': None
                }
            
            # Make prediction
            prediction = self._downtime_classifier.predict(current_features)
            
            # Add duration prediction (simple heuristic based on category)
            predicted_duration = self._estimate_duration_from_category(
                prediction['predicted_category'], current_features
            )
            prediction['predicted_duration'] = predicted_duration
            
            # Log prediction
            self._log_prediction(
                machine_id=machine_id,
                prediction_type='downtime',
                model_name='downtime_classifier',
                predicted_value=prediction['predicted_category'],
                confidence=prediction['confidence'],
                probability_scores=prediction['probability_scores'],
                input_features=current_features
            )
            
            return prediction
            
        except Exception as e:
            logger.error(f"Downtime prediction error for machine {machine_id}: {str(e)}")
            return {
                'error': str(e),
                'predicted_category': 'error',
                'probability_scores': {},
                'confidence': 0.0,
                'predicted_duration': None
            }
    
    def predict_maintenance(self, machine_id: int,
                          current_features: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Predict maintenance needs for a machine"""
        
        try:
            # Extract features if not provided
            if current_features is None:
                current_features = self.feature_engineer.extract_features_from_records(
                    machine_id, lookback_days=30
                )
            
            # Check if predictor is available
            if not self._maintenance_predictor or not self._maintenance_predictor.is_trained:
                # Fallback prediction based on simple heuristics
                return self._fallback_maintenance_prediction(current_features)
            
            # Make prediction
            prediction = self._maintenance_predictor.predict(current_features)
            
            # Log prediction
            self._log_prediction(
                machine_id=machine_id,
                prediction_type='maintenance',
                model_name='maintenance_predictor',
                predicted_value=str(prediction['hours_until_maintenance']),
                confidence=prediction['confidence'],
                probability_scores={},
                input_features=current_features
            )
            
            return prediction
            
        except Exception as e:
            logger.error(f"Maintenance prediction error for machine {machine_id}: {str(e)}")
            return {
                'error': str(e),
                'hours_until_maintenance': 168,  # Default to 1 week
                'maintenance_due_date': datetime.utcnow(),
                'risk_level': 'unknown',
                'recommended_actions': ['Contact support'],
                'confidence': 0.0
            }
    
    def _estimate_duration_from_category(self, category: str, features: Dict[str, Any]) -> int:
        """Estimate duration based on predicted category and historical data"""
        
        # Use historical averages from features
        category_mean_key = f"{category}_mean"
        if category_mean_key in features and features[category_mean_key] > 0:
            return int(features[category_mean_key])
        
        # Fallback durations (in seconds) based on category
        category_durations = {
            'setup_time': 1800,        # 30 minutes
            'maintenance_time': 3600,   # 1 hour
            'tooling_time': 900,       # 15 minutes
            'adjustment_time': 600,    # 10 minutes
            'idle_time': 1200,         # 20 minutes
            'engineering_time': 2700,  # 45 minutes
            'dressing_time': 450,      # 7.5 minutes
            'waiting_setup_time': 300, # 5 minutes
            'not_feeding_time': 180,   # 3 minutes
            'buy_in_time': 600,        # 10 minutes
            'break_shift_change_time': 2400  # 40 minutes
        }
        
        return category_durations.get(category, 1800)  # Default 30 minutes
    
    def _fallback_maintenance_prediction(self, features: Dict[str, Any]) -> Dict[str, Any]:
        """Fallback maintenance prediction when ML model is not available"""
        
        from datetime import datetime, timedelta
        
        # Simple heuristic based on maintenance history
        maintenance_mean = features.get('maintenance_time_mean', 0)
        maintenance_trend = features.get('maintenance_time_trend', 0)
        
        # Calculate hours until maintenance
        base_hours = 168  # 1 week default
        
        if maintenance_mean > 3600:  # More than 1 hour average maintenance
            base_hours = 72  # 3 days
        elif maintenance_mean > 1800:  # More than 30 minutes
            base_hours = 120  # 5 days
        
        # Adjust for trend
        if maintenance_trend > 0:
            base_hours *= 0.8  # Sooner maintenance if increasing trend
        
        hours_until_maintenance = max(base_hours, 24)  # At least 1 day
        
        return {
            'hours_until_maintenance': hours_until_maintenance,
            'maintenance_due_date': datetime.utcnow() + timedelta(hours=hours_until_maintenance),
            'risk_level': 'medium' if hours_until_maintenance < 72 else 'low',
            'recommended_actions': [
                'Schedule maintenance review',
                'Check equipment condition',
                'Review maintenance logs'
            ],
            'confidence': 0.6  # Lower confidence for heuristic
        }
    
    def train_models(self, **kwargs) -> Dict[str, Any]:
        """Trigger model training"""
        
        try:
            training_results = self.trainer.train_all_models(**kwargs)
            
            # Reload models if training was successful
            if training_results.get('success', False):
                self._load_models()
            
            return training_results
            
        except Exception as e:
            logger.error(f"Model training error: {str(e)}")
            return {
                'success': False,
                'error': str(e),
                'training_id': None
            }
    
    def retrain_model(self, model_type: str, **kwargs) -> Dict[str, Any]:
        """Retrain a specific model"""
        
        try:
            training_results = self.trainer.retrain_model(model_type, **kwargs)
            
            # Reload specific model
            if model_type == 'downtime_classifier':
                self._downtime_classifier = DowntimeClassifier(model_path=settings.MODEL_PATH)
                classifier_files = [f for f in os.listdir(settings.MODEL_PATH) 
                                  if f.startswith('downtime_classifier') and f.endswith('.pkl')]
                if classifier_files:
                    latest_classifier = sorted(classifier_files)[-1]
                    self._downtime_classifier.load_model(latest_classifier)
            
            elif model_type == 'maintenance_predictor':
                self._maintenance_predictor = MaintenancePredictor(model_path=settings.MODEL_PATH)
                predictor_files = [f for f in os.listdir(settings.MODEL_PATH)
                                 if f.startswith('maintenance_predictor') and f.endswith('.pkl')]
                if predictor_files:
                    latest_predictor = sorted(predictor_files)[-1]
                    self._maintenance_predictor.load_model(latest_predictor)
            
            return {
                'success': True,
                'model_type': model_type,
                'results': training_results
            }
            
        except Exception as e:
            logger.error(f"Model retraining error: {str(e)}")
            return {
                'success': False,
                'error': str(e),
                'model_type': model_type
            }
    
    def get_model_performance(self) -> List[Dict[str, Any]]:
        """Get performance metrics for all models"""
        
        performance_data = []
        
        try:
            # Get downtime classifier performance
            if self._downtime_classifier and self._downtime_classifier.is_trained:
                feature_importance = self._downtime_classifier.get_feature_importance()
                performance_data.append({
                    'model_name': 'downtime_classifier',
                    'model_type': 'classification',
                    'is_trained': True,
                    'feature_importance': feature_importance
                })
            else:
                performance_data.append({
                    'model_name': 'downtime_classifier',
                    'model_type': 'classification',
                    'is_trained': False,
                    'feature_importance': {}
                })
            
            # Get maintenance predictor performance
            if self._maintenance_predictor and self._maintenance_predictor.is_trained:
                feature_importance = self._maintenance_predictor.get_feature_importance()
                performance_data.append({
                    'model_name': 'maintenance_predictor',
                    'model_type': 'regression',
                    'is_trained': True,
                    'feature_importance': feature_importance
                })
            else:
                performance_data.append({
                    'model_name': 'maintenance_predictor',
                    'model_type': 'regression',
                    'is_trained': False,
                    'feature_importance': {}
                })
            
        except Exception as e:
            logger.error(f"Error getting model performance: {str(e)}")
        
        return performance_data
    
    def _log_prediction(self, machine_id: int, prediction_type: str, model_name: str,
                       predicted_value: str, confidence: float,
                       probability_scores: Dict[str, Any],
                       input_features: Dict[str, Any]) -> None:
        """Log prediction to database"""
        
        try:
            prediction_log = PredictionLog(
                machine_id=machine_id,
                model_name=model_name,
                prediction_type=prediction_type,
                predicted_value=predicted_value,
                confidence=confidence,
                probability_scores=str(probability_scores),
                input_features=str(input_features),
                timestamp=datetime.utcnow()
            )
            
            self.db.add(prediction_log)
            self.db.commit()
            
        except Exception as e:
            logger.error(f"Error logging prediction: {str(e)}")
            self.db.rollback()
    
    def get_prediction_history(self, machine_id: int, 
                             prediction_type: Optional[str] = None,
                             limit: int = 100) -> List[Dict[str, Any]]:
        """Get prediction history for a machine"""
        
        try:
            query = self.db.query(PredictionLog).filter(
                PredictionLog.machine_id == machine_id
            )
            
            if prediction_type:
                query = query.filter(PredictionLog.prediction_type == prediction_type)
            
            logs = query.order_by(PredictionLog.timestamp.desc()).limit(limit).all()
            
            history = []
            for log in logs:
                history.append({
                    'timestamp': log.timestamp,
                    'model_name': log.model_name,
                    'prediction_type': log.prediction_type,
                    'predicted_value': log.predicted_value,
                    'confidence': log.confidence
                })
            
            return history
            
        except Exception as e:
            logger.error(f"Error getting prediction history: {str(e)}")
            return []