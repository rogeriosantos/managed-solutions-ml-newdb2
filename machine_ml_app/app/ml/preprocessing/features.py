import pandas as pd
import numpy as np
from typing import Dict, List, Any, Optional
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from app.models.database import DowntimeRecord, Machine

class FeatureEngineer:
    
    def __init__(self, db: Session):
        self.db = db
        self.downtime_categories = [
            'setup_time', 'waiting_setup_time', 'not_feeding_time',
            'adjustment_time', 'dressing_time', 'tooling_time',
            'engineering_time', 'maintenance_time', 'buy_in_time',
            'break_shift_change_time', 'idle_time'
        ]
    
    def extract_features_from_records(self, machine_id: int, lookback_days: int = 30) -> Dict[str, Any]:
        """Extract features for a specific machine based on historical data"""
        
        # Get historical downtime records
        cutoff_date = datetime.utcnow() - timedelta(days=lookback_days)
        records = self.db.query(DowntimeRecord).filter(
            DowntimeRecord.machine_id == machine_id,
            DowntimeRecord.timestamp >= cutoff_date
        ).all()
        
        if not records:
            return self._get_default_features()
        
        df = self._records_to_dataframe(records)
        features = {}
        
        # Basic statistics
        features.update(self._calculate_basic_stats(df))
        
        # Time-based features
        features.update(self._calculate_time_features(df))
        
        # Trend features
        features.update(self._calculate_trend_features(df))
        
        # Ratio features
        features.update(self._calculate_ratio_features(df))
        
        # Pattern features
        features.update(self._calculate_pattern_features(df))
        
        return features
    
    def _records_to_dataframe(self, records: List[DowntimeRecord]) -> pd.DataFrame:
        """Convert database records to pandas DataFrame"""
        data = []
        for record in records:
            row = {
                'timestamp': record.timestamp,
                'total_downtime': record.total_downtime
            }
            for category in self.downtime_categories:
                row[category] = getattr(record, category)
            data.append(row)
        
        df = pd.DataFrame(data)
        df['timestamp'] = pd.to_datetime(df['timestamp'])
        df = df.sort_values('timestamp')
        return df
    
    def _calculate_basic_stats(self, df: pd.DataFrame) -> Dict[str, Any]:
        """Calculate basic statistical features"""
        features = {}
        
        # Total downtime statistics
        features['total_downtime_mean'] = df['total_downtime'].mean()
        features['total_downtime_std'] = df['total_downtime'].std()
        features['total_downtime_median'] = df['total_downtime'].median()
        features['total_downtime_max'] = df['total_downtime'].max()
        features['total_downtime_min'] = df['total_downtime'].min()
        
        # Category-specific means
        for category in self.downtime_categories:
            features[f'{category}_mean'] = df[category].mean()
            features[f'{category}_std'] = df[category].std()
        
        # Record count
        features['record_count'] = len(df)
        
        return features
    
    def _calculate_time_features(self, df: pd.DataFrame) -> Dict[str, Any]:
        """Calculate time-based features"""
        features = {}
        
        if len(df) == 0:
            return features
        
        df['hour'] = df['timestamp'].dt.hour
        df['day_of_week'] = df['timestamp'].dt.dayofweek
        df['is_weekend'] = df['day_of_week'].isin([5, 6]).astype(int)
        
        # Hour-based patterns
        features['avg_downtime_morning'] = df[df['hour'].between(6, 12)]['total_downtime'].mean()
        features['avg_downtime_afternoon'] = df[df['hour'].between(12, 18)]['total_downtime'].mean()
        features['avg_downtime_evening'] = df[df['hour'].between(18, 24)]['total_downtime'].mean()
        features['avg_downtime_night'] = df[df['hour'].between(0, 6)]['total_downtime'].mean()
        
        # Weekend vs weekday
        features['avg_downtime_weekday'] = df[df['is_weekend'] == 0]['total_downtime'].mean()
        features['avg_downtime_weekend'] = df[df['is_weekend'] == 1]['total_downtime'].mean()
        
        # Replace NaN with 0
        for key in features:
            if pd.isna(features[key]):
                features[key] = 0
        
        return features
    
    def _calculate_trend_features(self, df: pd.DataFrame) -> Dict[str, Any]:
        """Calculate trend-based features"""
        features = {}
        
        if len(df) < 3:
            return {
                'downtime_trend_slope': 0,
                'setup_time_trend': 0,
                'maintenance_time_trend': 0
            }
        
        # Calculate trends using simple linear regression slope
        df = df.copy()
        df['days_from_start'] = (df['timestamp'] - df['timestamp'].min()).dt.days
        
        # Overall downtime trend
        features['downtime_trend_slope'] = self._calculate_slope(
            df['days_from_start'], df['total_downtime']
        )
        
        # Category-specific trends
        features['setup_time_trend'] = self._calculate_slope(
            df['days_from_start'], df['setup_time']
        )
        features['maintenance_time_trend'] = self._calculate_slope(
            df['days_from_start'], df['maintenance_time']
        )
        
        return features
    
    def _calculate_slope(self, x: pd.Series, y: pd.Series) -> float:
        """Calculate simple linear regression slope"""
        if len(x) < 2 or y.std() == 0:
            return 0
        
        return np.polyfit(x, y, 1)[0]
    
    def _calculate_ratio_features(self, df: pd.DataFrame) -> Dict[str, Any]:
        """Calculate ratio-based features"""
        features = {}
        
        if len(df) == 0:
            return features
        
        total_downtime_sum = df['total_downtime'].sum()
        
        if total_downtime_sum == 0:
            for category in self.downtime_categories:
                features[f'{category}_ratio'] = 0
        else:
            for category in self.downtime_categories:
                category_sum = df[category].sum()
                features[f'{category}_ratio'] = category_sum / total_downtime_sum
        
        return features
    
    def _calculate_pattern_features(self, df: pd.DataFrame) -> Dict[str, Any]:
        """Calculate pattern-based features"""
        features = {}
        
        if len(df) < 5:
            return {
                'downtime_volatility': 0,
                'high_downtime_frequency': 0,
                'zero_downtime_frequency': 0
            }
        
        # Volatility (coefficient of variation)
        mean_downtime = df['total_downtime'].mean()
        if mean_downtime > 0:
            features['downtime_volatility'] = df['total_downtime'].std() / mean_downtime
        else:
            features['downtime_volatility'] = 0
        
        # High downtime frequency (above 75th percentile)
        high_threshold = df['total_downtime'].quantile(0.75)
        features['high_downtime_frequency'] = (df['total_downtime'] > high_threshold).sum() / len(df)
        
        # Zero downtime frequency
        features['zero_downtime_frequency'] = (df['total_downtime'] == 0).sum() / len(df)
        
        return features
    
    def _get_default_features(self) -> Dict[str, Any]:
        """Return default features when no historical data is available"""
        features = {
            'total_downtime_mean': 0,
            'total_downtime_std': 0,
            'total_downtime_median': 0,
            'total_downtime_max': 0,
            'total_downtime_min': 0,
            'record_count': 0,
            'downtime_trend_slope': 0,
            'setup_time_trend': 0,
            'maintenance_time_trend': 0,
            'downtime_volatility': 0,
            'high_downtime_frequency': 0,
            'zero_downtime_frequency': 0,
            'avg_downtime_morning': 0,
            'avg_downtime_afternoon': 0,
            'avg_downtime_evening': 0,
            'avg_downtime_night': 0,
            'avg_downtime_weekday': 0,
            'avg_downtime_weekend': 0
        }
        
        # Category means, stds, and ratios
        for category in self.downtime_categories:
            features[f'{category}_mean'] = 0
            features[f'{category}_std'] = 0
            features[f'{category}_ratio'] = 0
        
        return features
    
    def prepare_training_data(self, lookback_days: int = 30) -> pd.DataFrame:
        """Prepare training data for ML models"""
        
        # Get all machines
        machines = self.db.query(Machine).all()
        training_data = []
        
        for machine in machines:
            # Get all downtime records for this machine
            records = self.db.query(DowntimeRecord).filter(
                DowntimeRecord.machine_id == machine.id
            ).order_by(DowntimeRecord.timestamp).all()
            
            if len(records) < 10:  # Skip machines with too few records
                continue
            
            # Create sliding window features
            for i in range(lookback_days, len(records)):
                # Use records[i-lookback_days:i] as features
                # Use records[i] as target
                
                historical_records = records[i-lookback_days:i]
                target_record = records[i]
                
                # Extract features from historical data
                features = self._extract_features_from_record_list(historical_records)
                
                # Add machine-specific features
                features['machine_id'] = machine.id
                features['machine_type'] = machine.machine_type
                
                # Add target variables
                features['target_total_downtime'] = target_record.total_downtime
                features['target_primary_category'] = self._get_primary_downtime_category(target_record)
                
                training_data.append(features)
        
        return pd.DataFrame(training_data)
    
    def _extract_features_from_record_list(self, records: List[DowntimeRecord]) -> Dict[str, Any]:
        """Extract features from a list of downtime records"""
        df = self._records_to_dataframe(records)
        features = {}
        
        features.update(self._calculate_basic_stats(df))
        features.update(self._calculate_time_features(df))
        features.update(self._calculate_trend_features(df))
        features.update(self._calculate_ratio_features(df))
        features.update(self._calculate_pattern_features(df))
        
        return features
    
    def _get_primary_downtime_category(self, record: DowntimeRecord) -> str:
        """Determine the primary downtime category for a record"""
        category_values = {}
        for category in self.downtime_categories:
            category_values[category] = getattr(record, category)
        
        # Return category with highest value
        primary_category = max(category_values, key=category_values.get)
        return primary_category