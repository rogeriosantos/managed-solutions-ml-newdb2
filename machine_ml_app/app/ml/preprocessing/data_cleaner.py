import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Optional
from datetime import datetime, timedelta

class DataCleaner:
    
    def __init__(self):
        self.downtime_categories = [
            'setup_time', 'waiting_setup_time', 'not_feeding_time',
            'adjustment_time', 'dressing_time', 'tooling_time',
            'engineering_time', 'maintenance_time', 'buy_in_time',
            'break_shift_change_time', 'idle_time'
        ]
    
    def clean_dataset(self, df: pd.DataFrame) -> pd.DataFrame:
        """Complete data cleaning pipeline"""
        df_clean = df.copy()
        
        # Basic cleaning
        df_clean = self._handle_missing_values(df_clean)
        df_clean = self._handle_negative_values(df_clean)
        df_clean = self._remove_duplicates(df_clean)
        
        # Outlier detection and handling
        df_clean = self._handle_outliers(df_clean)
        
        # Data validation
        df_clean = self._validate_data_consistency(df_clean)
        
        # Feature engineering additions
        df_clean = self._add_derived_features(df_clean)
        
        return df_clean
    
    def _handle_missing_values(self, df: pd.DataFrame) -> pd.DataFrame:
        """Handle missing values in the dataset"""
        df_clean = df.copy()
        
        # For downtime categories, missing values should be 0
        for category in self.downtime_categories:
            if category in df_clean.columns:
                df_clean[category] = df_clean[category].fillna(0)
        
        # For total_downtime, recalculate if missing
        if 'total_downtime' in df_clean.columns:
            mask = df_clean['total_downtime'].isna()
            if mask.any():
                df_clean.loc[mask, 'total_downtime'] = df_clean.loc[mask, self.downtime_categories].sum(axis=1)
        
        # For timestamps, forward fill or use current time
        if 'timestamp' in df_clean.columns:
            df_clean['timestamp'] = df_clean['timestamp'].fillna(method='ffill')
            df_clean['timestamp'] = df_clean['timestamp'].fillna(datetime.utcnow())
        
        return df_clean
    
    def _handle_negative_values(self, df: pd.DataFrame) -> pd.DataFrame:
        """Handle negative values in downtime data"""
        df_clean = df.copy()
        
        # Downtime values should not be negative
        for category in self.downtime_categories:
            if category in df_clean.columns:
                df_clean[category] = df_clean[category].clip(lower=0)
        
        if 'total_downtime' in df_clean.columns:
            df_clean['total_downtime'] = df_clean['total_downtime'].clip(lower=0)
        
        return df_clean
    
    def _remove_duplicates(self, df: pd.DataFrame) -> pd.DataFrame:
        """Remove duplicate records"""
        # Define columns to consider for duplicates
        duplicate_cols = ['machine_id', 'timestamp']
        
        # Keep first occurrence of duplicates
        df_clean = df.drop_duplicates(subset=duplicate_cols, keep='first')
        
        return df_clean
    
    def _handle_outliers(self, df: pd.DataFrame) -> pd.DataFrame:
        """Detect and handle outliers using IQR method"""
        df_clean = df.copy()
        
        for category in self.downtime_categories + ['total_downtime']:
            if category in df_clean.columns:
                df_clean = self._handle_outliers_for_column(df_clean, category)
        
        return df_clean
    
    def _handle_outliers_for_column(self, df: pd.DataFrame, column: str) -> pd.DataFrame:
        """Handle outliers for a specific column using IQR method"""
        if df[column].std() == 0:  # No variation in data
            return df
        
        Q1 = df[column].quantile(0.25)
        Q3 = df[column].quantile(0.75)
        IQR = Q3 - Q1
        
        # Define outlier bounds
        lower_bound = Q1 - 3.0 * IQR  # More conservative than 1.5
        upper_bound = Q3 + 3.0 * IQR
        
        # Cap outliers instead of removing them
        df[column] = df[column].clip(lower=max(0, lower_bound), upper=upper_bound)
        
        return df
    
    def _validate_data_consistency(self, df: pd.DataFrame) -> pd.DataFrame:
        """Validate data consistency and fix issues"""
        df_clean = df.copy()
        
        # Ensure total_downtime equals sum of categories
        if 'total_downtime' in df_clean.columns:
            category_cols = [col for col in self.downtime_categories if col in df_clean.columns]
            calculated_total = df_clean[category_cols].sum(axis=1)
            
            # Allow small differences (due to rounding)
            tolerance = 1  # 1 second tolerance
            large_diff_mask = abs(df_clean['total_downtime'] - calculated_total) > tolerance
            
            # Update total_downtime where differences are large
            df_clean.loc[large_diff_mask, 'total_downtime'] = calculated_total[large_diff_mask]
        
        # Ensure timestamps are in reasonable range
        if 'timestamp' in df_clean.columns:
            current_time = datetime.utcnow()
            one_year_ago = current_time - timedelta(days=365)
            future_limit = current_time + timedelta(days=1)
            
            # Cap timestamps to reasonable range
            df_clean['timestamp'] = pd.to_datetime(df_clean['timestamp'])
            df_clean['timestamp'] = df_clean['timestamp'].clip(lower=one_year_ago, upper=future_limit)
        
        return df_clean
    
    def _add_derived_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """Add derived features during cleaning"""
        df_clean = df.copy()
        
        # Add time-based features
        if 'timestamp' in df_clean.columns:
            df_clean['timestamp'] = pd.to_datetime(df_clean['timestamp'])
            df_clean['hour'] = df_clean['timestamp'].dt.hour
            df_clean['day_of_week'] = df_clean['timestamp'].dt.dayofweek
            df_clean['is_weekend'] = df_clean['day_of_week'].isin([5, 6]).astype(int)
            df_clean['month'] = df_clean['timestamp'].dt.month
        
        # Add efficiency indicators
        if 'total_downtime' in df_clean.columns:
            # Categorize downtime levels
            df_clean['downtime_level'] = pd.cut(
                df_clean['total_downtime'],
                bins=[0, 300, 1800, 7200, float('inf')],  # 0-5min, 5-30min, 30min-2hr, 2hr+
                labels=['low', 'medium', 'high', 'critical']
            )
        
        return df_clean
    
    def get_data_quality_report(self, df: pd.DataFrame) -> Dict[str, any]:
        """Generate a data quality report"""
        report = {
            'total_records': len(df),
            'missing_values': {},
            'negative_values': {},
            'outliers': {},
            'data_types': {},
            'summary_stats': {}
        }
        
        for col in df.columns:
            # Missing values
            missing_count = df[col].isna().sum()
            report['missing_values'][col] = {
                'count': int(missing_count),
                'percentage': float(missing_count / len(df) * 100)
            }
            
            # Data types
            report['data_types'][col] = str(df[col].dtype)
            
            # For numeric columns
            if df[col].dtype in ['int64', 'float64']:
                # Negative values
                if col in self.downtime_categories + ['total_downtime']:
                    negative_count = (df[col] < 0).sum()
                    report['negative_values'][col] = int(negative_count)
                
                # Outliers (using IQR method)
                if df[col].std() > 0:
                    Q1 = df[col].quantile(0.25)
                    Q3 = df[col].quantile(0.75)
                    IQR = Q3 - Q1
                    lower_bound = Q1 - 1.5 * IQR
                    upper_bound = Q3 + 1.5 * IQR
                    outlier_count = ((df[col] < lower_bound) | (df[col] > upper_bound)).sum()
                    report['outliers'][col] = int(outlier_count)
                
                # Summary statistics
                report['summary_stats'][col] = {
                    'mean': float(df[col].mean()),
                    'std': float(df[col].std()),
                    'min': float(df[col].min()),
                    'max': float(df[col].max()),
                    'median': float(df[col].median())
                }
        
        return report
    
    def validate_cimco_data_format(self, df: pd.DataFrame) -> Tuple[bool, List[str]]:
        """Validate that DataFrame matches expected CIMCO data format"""
        errors = []
        
        # Expected columns from CIMCO data
        expected_columns = [
            'SetupTime', 'WaitingSetupTime', 'NotFeedingTime',
            'AdjustmentTime', 'DressingTime', 'ToolingTime',
            'EngineeringTime', 'MaintenanceTime', 'BuyInTime',
            'BreakShiftChangeTime', 'IdleTime'
        ]
        
        # Check for required columns
        missing_columns = [col for col in expected_columns if col not in df.columns]
        if missing_columns:
            errors.append(f"Missing required columns: {missing_columns}")
        
        # Check data types
        for col in expected_columns:
            if col in df.columns:
                if not pd.api.types.is_numeric_dtype(df[col]):
                    errors.append(f"Column '{col}' should be numeric")
        
        # Check for reasonable value ranges
        for col in expected_columns:
            if col in df.columns:
                if df[col].min() < 0:
                    errors.append(f"Column '{col}' contains negative values")
                
                # Check for extremely large values (more than 24 hours in seconds)
                if df[col].max() > 86400:
                    errors.append(f"Column '{col}' contains values larger than 24 hours")
        
        is_valid = len(errors) == 0
        return is_valid, errors