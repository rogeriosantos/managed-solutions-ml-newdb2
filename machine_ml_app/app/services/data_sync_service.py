from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session
from datetime import datetime, timedelta
import logging
import pandas as pd

from app.core.railway_database import RailwayDBConnection
from app.services.ml_service import MLService
from app.crud.machine import get_machines

logger = logging.getLogger(__name__)

class DataSyncService:
    
    def __init__(self, db: Session):
        self.db = db
        self.railway_db = RailwayDBConnection()
        self.ml_service = MLService(db)
    
    def discover_railway_schema(self) -> Dict[str, Any]:
        """Discover and analyze the Railway database schema"""
        
        try:
            discovery_results = {
                'connection_status': self.railway_db.test_connection(),
                'tables': {},
                'recommended_mappings': {},
                'cimco_data_found': False
            }
            
            # Get all tables
            tables = self.railway_db.get_tables()
            
            for table_name in tables:
                schema = self.railway_db.get_table_schema(table_name)
                discovery_results['tables'][table_name] = schema
                
                # Look for CIMCO-like columns
                column_names = [col['column_name'].lower() for col in schema]
                
                cimco_indicators = [
                    'setuptime', 'maintenancetime', 'idletime', 'toolingtime',
                    'engineeringtime', 'adjustmenttime', 'dressingtime'
                ]
                
                matching_columns = [col for col in cimco_indicators if any(col in name for name in column_names)]
                
                if len(matching_columns) >= 3:  # If we find 3+ matching columns
                    discovery_results['cimco_data_found'] = True
                    discovery_results['recommended_mappings'][table_name] = {
                        'table_type': 'downtime_records',
                        'matching_columns': matching_columns,
                        'confidence': len(matching_columns) / len(cimco_indicators)
                    }
            
            return discovery_results
            
        except Exception as e:
            logger.error(f"Error discovering Railway schema: {str(e)}")
            return {
                'error': str(e),
                'connection_status': {'connected': False}
            }
    
    def auto_detect_cimco_table(self) -> Optional[Dict[str, Any]]:
        """Automatically detect which table contains CIMCO downtime data"""
        
        try:
            tables = self.railway_db.get_tables()
            
            for table_name in tables:
                # Try to get a sample of data
                try:
                    sample_query = f"SELECT * FROM {table_name} LIMIT 5"
                    sample_df = self.railway_db.query_data(sample_query)
                    
                    if sample_df.empty:
                        continue
                    
                    # Check for CIMCO column patterns
                    columns = [col.lower() for col in sample_df.columns]
                    
                    required_cimco_columns = [
                        'setuptime', 'maintenancetime', 'idletime', 'toolingtime'
                    ]
                    
                    matches = sum(1 for req_col in required_cimco_columns 
                                if any(req_col in col for col in columns))
                    
                    if matches >= 2:  # Found at least 2 matching columns
                        return {
                            'table_name': table_name,
                            'columns': list(sample_df.columns),
                            'sample_data': sample_df.to_dict('records'),
                            'confidence': matches / len(required_cimco_columns),
                            'row_count': len(sample_df)
                        }
                        
                except Exception as e:
                    logger.warning(f"Could not analyze table {table_name}: {str(e)}")
                    continue
            
            return None
            
        except Exception as e:
            logger.error(f"Error auto-detecting CIMCO table: {str(e)}")
            return None
    
    def create_custom_sync_query(self, table_name: str, column_mappings: Dict[str, str]) -> str:
        """Create a custom query for syncing data based on column mappings"""
        
        # Standard CIMCO columns we expect
        expected_columns = [
            'SetupTime', 'WaitingSetupTime', 'NotFeedingTime',
            'AdjustmentTime', 'DressingTime', 'ToolingTime',
            'EngineeringTime', 'MaintenanceTime', 'BuyInTime',
            'BreakShiftChangeTime', 'IdleTime'
        ]
        
        # Build SELECT clause with column mappings
        select_parts = []
        
        for expected_col in expected_columns:
            if expected_col in column_mappings:
                railway_col = column_mappings[expected_col]
                select_parts.append(f"{railway_col} as {expected_col}")
            else:
                # Default to 0 if column not mapped
                select_parts.append(f"0 as {expected_col}")
        
        # Add other important columns if mapped
        if 'machine_id' in column_mappings:
            select_parts.insert(0, f"{column_mappings['machine_id']} as machine_id")
        else:
            select_parts.insert(0, "1 as machine_id")  # Default machine
        
        if 'timestamp' in column_mappings:
            select_parts.append(f"{column_mappings['timestamp']} as timestamp")
        else:
            select_parts.append("NOW() as timestamp")
        
        if 'job_id' in column_mappings:
            select_parts.append(f"{column_mappings['job_id']} as job_id")
        
        if 'operator_id' in column_mappings:
            select_parts.append(f"{column_mappings['operator_id']} as operator_id")
        
        query = f"""
        SELECT 
            {', '.join(select_parts)}
        FROM {table_name}
        WHERE 1=1
        """
        
        return query
    
    def sync_with_custom_mapping(self, 
                                table_name: str,
                                column_mappings: Dict[str, str],
                                days_back: int = 30,
                                batch_size: int = 1000) -> Dict[str, Any]:
        """Sync data using custom column mappings"""
        
        try:
            # Create custom query
            base_query = self.create_custom_sync_query(table_name, column_mappings)
            
            # Add time filter if timestamp column is mapped
            if 'timestamp' in column_mappings:
                start_date = datetime.utcnow() - timedelta(days=days_back)
                base_query += f" AND {column_mappings['timestamp']} >= '{start_date.strftime('%Y-%m-%d')}'"
            
            base_query += f" ORDER BY {column_mappings.get('timestamp', 'id')} DESC LIMIT {batch_size * 10}"
            
            # Execute query
            data_df = self.railway_db.query_data(base_query)
            
            if data_df.empty:
                return {
                    'success': False,
                    'message': 'No data found with current mappings',
                    'synced_records': 0
                }
            
            # Process and sync to local database
            from app.crud.machine import create_downtime_record
            from app.schemas.machine import DowntimeDataCreate
            
            synced_count = 0
            errors = []
            
            for _, row in data_df.iterrows():
                try:
                    downtime_data = DowntimeDataCreate(
                        machine_id=int(row.get('machine_id', 1)),
                        job_id=row.get('job_id'),
                        operator_id=row.get('operator_id'),
                        setup_time=int(row.get('SetupTime', 0)),
                        waiting_setup_time=int(row.get('WaitingSetupTime', 0)),
                        not_feeding_time=int(row.get('NotFeedingTime', 0)),
                        adjustment_time=int(row.get('AdjustmentTime', 0)),
                        dressing_time=int(row.get('DressingTime', 0)),
                        tooling_time=int(row.get('ToolingTime', 0)),
                        engineering_time=int(row.get('EngineeringTime', 0)),
                        maintenance_time=int(row.get('MaintenanceTime', 0)),
                        buy_in_time=int(row.get('BuyInTime', 0)),
                        break_shift_change_time=int(row.get('BreakShiftChangeTime', 0)),
                        idle_time=int(row.get('IdleTime', 0)),
                        timestamp=pd.to_datetime(row.get('timestamp', datetime.utcnow()))
                    )
                    
                    create_downtime_record(self.db, downtime_data)
                    synced_count += 1
                    
                except Exception as e:
                    errors.append(str(e))
            
            self.db.commit()
            
            return {
                'success': True,
                'synced_records': synced_count,
                'total_records_found': len(data_df),
                'errors': errors[:5],  # First 5 errors
                'query_used': base_query
            }
            
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error in custom sync: {str(e)}")
            return {
                'success': False,
                'error': str(e),
                'synced_records': 0
            }
    
    def setup_automated_sync(self, 
                            table_name: str,
                            column_mappings: Dict[str, str],
                            sync_interval_hours: int = 24) -> Dict[str, Any]:
        """Setup automated data synchronization"""
        
        # This would typically integrate with a scheduler like Celery
        # For now, we'll return configuration information
        
        sync_config = {
            'enabled': True,
            'table_name': table_name,
            'column_mappings': column_mappings,
            'sync_interval_hours': sync_interval_hours,
            'next_sync': datetime.utcnow() + timedelta(hours=sync_interval_hours),
            'status': 'configured'
        }
        
        # Save configuration (in a real implementation, this would be stored in database)
        logger.info(f"Automated sync configured: {sync_config}")
        
        return sync_config
    
    def get_sync_recommendations(self) -> Dict[str, Any]:
        """Get recommendations for setting up data sync"""
        
        recommendations = {
            'steps': [
                "1. Test connection to Railway database",
                "2. Discover database schema and tables", 
                "3. Identify table containing CIMCO downtime data",
                "4. Map Railway columns to CIMCO standard columns",
                "5. Test sync with small batch",
                "6. Setup full sync and automation"
            ],
            'endpoints': {
                'test_connection': '/api/v1/railway/test-connection',
                'discover_schema': '/api/v1/railway/tables',
                'auto_detect': '/api/v1/railway/data-preview',
                'custom_sync': '/api/v1/railway/sync/downtime'
            },
            'column_mappings_example': {
                'SetupTime': 'setup_time_column',
                'MaintenanceTime': 'maint_time_col',
                'IdleTime': 'idle_duration',
                'machine_id': 'machine_identifier',
                'timestamp': 'record_time'
            }
        }
        
        return recommendations
    
    def close(self):
        """Close database connections"""
        if self.railway_db:
            self.railway_db.close()