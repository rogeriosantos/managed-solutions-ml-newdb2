from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta
import pandas as pd
import logging

from app.core.database import get_db
from app.core.railway_database import RailwayDBConnection
from app.services.ml_service import MLService
from app.services.data_sync_service import DataSyncService

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/test-connection")
async def test_railway_connection():
    """Test connection to Railway MySQL database"""
    try:
        railway_db = RailwayDBConnection()
        connection_status = railway_db.test_connection()
        railway_db.close()

        return connection_status
    except Exception as e:
        return {"connected": False, "error": str(e)}


@router.get("/tables")
async def get_railway_tables():
    """Get list of tables in Railway database"""
    try:
        railway_db = RailwayDBConnection()
        tables = railway_db.get_tables()
        railway_db.close()

        return {"tables": tables, "count": len(tables)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching tables: {str(e)}")


@router.get("/schema/{table_name}")
async def get_table_schema(table_name: str):
    """Get schema for a specific table"""
    try:
        railway_db = RailwayDBConnection()
        schema = railway_db.get_table_schema(table_name)
        railway_db.close()

        return {"table_name": table_name, "columns": schema}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching schema: {str(e)}")


@router.post("/query")
async def execute_custom_query(query_data: Dict[str, Any]):
    """Execute a custom SQL query on Railway database"""
    try:
        query = query_data.get("query")
        params = query_data.get("params", {})
        limit = query_data.get("limit", 1000)

        if not query:
            raise HTTPException(status_code=400, detail="Query is required")

        # Add LIMIT if not present in query
        if "LIMIT" not in query.upper():
            query += f" LIMIT {limit}"

        railway_db = RailwayDBConnection()
        result_df = railway_db.query_data(query, params)
        railway_db.close()

        # Convert DataFrame to JSON
        if result_df.empty:
            return {"data": [], "columns": [], "row_count": 0}

        return {
            "data": result_df.to_dict("records"),
            "columns": list(result_df.columns),
            "row_count": len(result_df),
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Query execution error: {str(e)}")


@router.get("/machines")
async def get_railway_machines():
    """Get list of machines from Railway joblog_ob table"""
    try:
        railway_db = RailwayDBConnection()
        machines_df = railway_db.get_machine_list()
        railway_db.close()

        if machines_df.empty:
            return {
                "machines": [],
                "count": 0,
                "message": "No machines found in Railway joblog_ob table",
            }

        return {
            "machines": machines_df.to_dict("records"),
            "count": len(machines_df),
            "source_table": "joblog_ob",
        }
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Error fetching machines: {str(e)}"
        )


@router.get("/downtime-data")
async def get_railway_downtime_data(
    machine_name: Optional[str] = None, days_back: int = 7, limit: int = 1000
):
    """Get data from Railway joblog_ob table"""
    try:
        start_date = datetime.utcnow() - timedelta(days=days_back)

        railway_db = RailwayDBConnection()
        data_df = railway_db.get_cimco_downtime_data(
            machine_name=machine_name, start_date=start_date, limit=limit
        )
        railway_db.close()

        if data_df.empty:
            return {
                "data": [],
                "count": 0,
                "message": "No data found in joblog_ob table",
            }

        return {
            "data": data_df.to_dict("records"),
            "count": len(data_df),
            "columns": list(data_df.columns),
            "source_table": "joblog_ob",
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching data: {str(e)}")


@router.post("/sync/machines")
async def sync_machines_from_railway(db: Session = Depends(get_db)):
    """Sync machine data from Railway joblog_ob table to local database"""
    try:
        railway_db = RailwayDBConnection()
        synced_count = railway_db.sync_machines_to_local(db)
        railway_db.close()

        return {
            "success": True,
            "synced_machines": synced_count,
            "source_table": "joblog_ob",
            "message": f"Successfully synced {synced_count} machines from Railway joblog_ob table",
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error syncing machines: {str(e)}")


@router.post("/sync/downtime")
async def sync_downtime_from_railway(
    days_back: int = 30, batch_size: int = 1000, db: Session = Depends(get_db)
):
    """Sync data from Railway joblog_ob table to local database"""
    try:
        railway_db = RailwayDBConnection()
        synced_count = railway_db.sync_downtime_data_to_local(
            db, days_back=days_back, batch_size=batch_size
        )
        railway_db.close()

        return {
            "success": True,
            "synced_records": synced_count,
            "days_back": days_back,
            "source_table": "joblog_ob",
            "message": f"Successfully synced {synced_count} records from Railway joblog_ob table",
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error syncing data: {str(e)}")


@router.post("/sync/all")
async def sync_all_data_from_railway(
    days_back: int = 30, batch_size: int = 1000, db: Session = Depends(get_db)
):
    """Sync all data (machines and downtime) from Railway to local database"""
    try:
        railway_db = RailwayDBConnection()

        # First sync machines
        machines_synced = railway_db.sync_machines_to_local(db)

        # Then sync downtime data
        downtime_synced = railway_db.sync_downtime_data_to_local(
            db, days_back=days_back, batch_size=batch_size
        )

        railway_db.close()

        return {
            "success": True,
            "machines_synced": machines_synced,
            "downtime_records_synced": downtime_synced,
            "days_back": days_back,
            "message": f"Successfully synced {machines_synced} machines and {downtime_synced} downtime records",
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error syncing data: {str(e)}")


@router.post("/train-from-railway")
async def train_models_from_railway_data(
    days_back: int = 60, auto_sync: bool = True, db: Session = Depends(get_db)
):
    """Train ML models using data from Railway database"""
    try:
        results = {"sync_results": None, "training_results": None, "success": False}

        # Optionally sync data first
        if auto_sync:
            railway_db = RailwayDBConnection()

            machines_synced = railway_db.sync_machines_to_local(db)
            downtime_synced = railway_db.sync_downtime_data_to_local(
                db, days_back=days_back, batch_size=1000
            )

            railway_db.close()

            results["sync_results"] = {
                "machines_synced": machines_synced,
                "downtime_records_synced": downtime_synced,
            }

        # Train models
        ml_service = MLService(db)
        training_results = ml_service.train_models(lookback_days=days_back)

        results["training_results"] = training_results
        results["success"] = training_results.get("success", False)

        return results

    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Error training models from Railway data: {str(e)}"
        )


@router.get("/data-preview")
async def preview_railway_data(table_name: str = "downtime_records", limit: int = 10):
    """Preview data from a Railway table"""
    try:
        railway_db = RailwayDBConnection()

        query = f"SELECT * FROM {table_name} ORDER BY timestamp DESC LIMIT {limit}"
        result_df = railway_db.query_data(query)

        railway_db.close()

        if result_df.empty:
            return {
                "data": [],
                "columns": [],
                "message": f"No data found in table {table_name}",
            }

        # Convert datetime columns to strings for JSON serialization
        for col in result_df.columns:
            if pd.api.types.is_datetime64_any_dtype(result_df[col]):
                result_df[col] = result_df[col].astype(str)

        return {
            "table_name": table_name,
            "data": result_df.to_dict("records"),
            "columns": list(result_df.columns),
            "row_count": len(result_df),
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error previewing data: {str(e)}")


@router.get("/discover-schema")
async def discover_railway_schema(db: Session = Depends(get_db)):
    """Discover and analyze Railway database schema for CIMCO data"""
    try:
        sync_service = DataSyncService(db)
        discovery_results = sync_service.discover_railway_schema()
        sync_service.close()

        return discovery_results
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Error discovering schema: {str(e)}"
        )


@router.get("/auto-detect-cimco")
async def auto_detect_cimco_table(db: Session = Depends(get_db)):
    """Automatically detect table containing CIMCO downtime data"""
    try:
        sync_service = DataSyncService(db)
        cimco_table = sync_service.auto_detect_cimco_table()
        sync_service.close()

        if not cimco_table:
            return {
                "found": False,
                "message": "No CIMCO-like table detected. You may need to provide custom column mappings.",
            }

        return {"found": True, "table_info": cimco_table}
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Error auto-detecting CIMCO table: {str(e)}"
        )


@router.post("/sync/custom")
async def sync_with_custom_mapping(
    sync_config: Dict[str, Any], db: Session = Depends(get_db)
):
    """Sync data using custom table and column mappings"""
    try:
        table_name = sync_config.get("table_name")
        column_mappings = sync_config.get("column_mappings", {})
        days_back = sync_config.get("days_back", 30)
        batch_size = sync_config.get("batch_size", 1000)

        if not table_name:
            raise HTTPException(status_code=400, detail="table_name is required")

        if not column_mappings:
            raise HTTPException(status_code=400, detail="column_mappings is required")

        sync_service = DataSyncService(db)
        sync_results = sync_service.sync_with_custom_mapping(
            table_name=table_name,
            column_mappings=column_mappings,
            days_back=days_back,
            batch_size=batch_size,
        )
        sync_service.close()

        return sync_results
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error in custom sync: {str(e)}")


@router.get("/setup-guide")
async def get_setup_guide(db: Session = Depends(get_db)):
    """Get step-by-step guide for setting up Railway database sync"""
    try:
        sync_service = DataSyncService(db)
        recommendations = sync_service.get_sync_recommendations()
        sync_service.close()

        return recommendations
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Error getting setup guide: {str(e)}"
        )


@router.post("/setup-automated-sync")
async def setup_automated_sync(
    sync_config: Dict[str, Any], db: Session = Depends(get_db)
):
    """Setup automated synchronization from Railway database"""
    try:
        table_name = sync_config.get("table_name")
        column_mappings = sync_config.get("column_mappings", {})
        sync_interval_hours = sync_config.get("sync_interval_hours", 24)

        if not table_name or not column_mappings:
            raise HTTPException(
                status_code=400, detail="table_name and column_mappings are required"
            )

        sync_service = DataSyncService(db)
        config_result = sync_service.setup_automated_sync(
            table_name=table_name,
            column_mappings=column_mappings,
            sync_interval_hours=sync_interval_hours,
        )
        sync_service.close()

        return config_result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Error setting up automated sync: {str(e)}"
        )


@router.get("/joblog-data")
async def get_joblog_data(
    limit: int = 100,
    offset: int = 0,
    machine: Optional[str] = None,
    job_number: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
):
    """Get data from the joblog_ob table with optional filtering"""
    try:
        railway_db = RailwayDBConnection()

        # Build the base query
        query = "SELECT * FROM joblog_ob WHERE 1=1"
        params = {}

        # Add filters if provided
        if machine:
            query += " AND machine = :machine"
            params["machine"] = machine

        if job_number:
            query += " AND JobNumber LIKE :job_number"
            params["job_number"] = f"%{job_number}%"

        if start_date:
            query += " AND StartTime >= :start_date"
            params["start_date"] = start_date

        if end_date:
            query += " AND EndTime <= :end_date"
            params["end_date"] = end_date

        # Add ordering and pagination
        query += " ORDER BY StartTime DESC"
        query += f" LIMIT {limit} OFFSET {offset}"

        result_df = railway_db.query_data(query, params)
        railway_db.close()

        if result_df.empty:
            return {
                "data": [],
                "columns": [],
                "row_count": 0,
                "message": "No job log data found",
            }

        return {
            "data": result_df.to_dict("records"),
            "columns": list(result_df.columns),
            "row_count": len(result_df),
            "filters_applied": {
                "machine": machine,
                "job_number": job_number,
                "start_date": start_date,
                "end_date": end_date,
                "limit": limit,
                "offset": offset,
            },
        }
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Error fetching joblog data: {str(e)}"
        )


@router.get("/joblog-summary")
async def get_joblog_summary():
    """Get summary statistics from the joblog_ob table"""
    try:
        railway_db = RailwayDBConnection()

        # Get basic count and date range
        summary_query = """
        SELECT 
            COUNT(*) as total_records,
            MIN(StartTime) as earliest_date,
            MAX(EndTime) as latest_date,
            COUNT(DISTINCT machine) as unique_machines
        FROM joblog_ob
        """

        summary_df = railway_db.query_data(summary_query)
        railway_db.close()

        if summary_df.empty:
            return {"message": "No data found in joblog_ob table"}

        return {"summary": summary_df.to_dict("records")[0], "table_name": "joblog_ob"}
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Error getting joblog summary: {str(e)}"
        )


@router.get("/debug-sync")
async def debug_sync_process(days_back: int = 30, limit: int = 10):
    """Debug the sync process to see what data would be synced"""
    try:
        from datetime import datetime, timedelta

        railway_db = RailwayDBConnection()

        # Get data that would be synced
        start_date = datetime.utcnow() - timedelta(days=days_back)
        railway_data = railway_db.get_cimco_downtime_data(
            machine_name=None, start_date=start_date, limit=limit
        )

        logger.info(f"Debug: Found {len(railway_data)} records for sync")
        logger.info(f"Debug: Start date filter: {start_date}")

        # Show filtering process like in the sync function
        initial_count = len(railway_data)
        completed_jobs_data = railway_data.copy()
        open_jobs_count = 0

        if not railway_data.empty and "EndTime" in railway_data.columns:
            # Convert EndTime to string and filter out records where EndTime indicates the job is still open
            endtime_str = railway_data["EndTime"].astype(str)
            completed_jobs_data = railway_data[
                (endtime_str != "1969-12-31 16:00:00")
                & (~endtime_str.str.startswith("1969-12-31"))
            ].copy()
            open_jobs_count = initial_count - len(completed_jobs_data)

        result = {
            "found_records": initial_count,
            "open_jobs_filtered_out": open_jobs_count,
            "completed_jobs_remaining": len(completed_jobs_data),
            "start_date_filter": start_date.isoformat(),
            "columns": list(railway_data.columns) if not railway_data.empty else [],
            "sample_data": [],  # We'll handle this separately to avoid numpy issues
            "completed_jobs_sample": [],
        }

        # Convert sample data safely - show both all data and completed jobs
        if not railway_data.empty:
            sample_df = railway_data.head(3)
            # Convert numpy types to native Python types
            for col in sample_df.columns:
                sample_df[col] = sample_df[col].astype(str)
            result["sample_data"] = sample_df.to_dict("records")

        # Show completed jobs sample
        if not completed_jobs_data.empty:
            completed_sample_df = completed_jobs_data.head(3)
            for col in completed_sample_df.columns:
                completed_sample_df[col] = completed_sample_df[col].astype(str)
            result["completed_jobs_sample"] = completed_sample_df.to_dict("records")

        # Test data processing on completed jobs
        if not completed_jobs_data.empty:
            test_row = completed_jobs_data.iloc[0]
            result["test_processing"] = {
                "machine_name": str(test_row.get("machine")),
                "job_id": str(test_row.get("JobNumber")),
                "operator_id": str(test_row.get("EmpID")),
                "setup_time": (
                    int(test_row.get("SetupTime"))
                    if test_row.get("SetupTime") is not None
                    else 0
                ),
                "start_time": str(test_row.get("StartTime")),
                "end_time": str(test_row.get("EndTime")),
            }

        railway_db.close()
        return result

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Debug error: {str(e)}")


@router.get("/debug-counts")
async def debug_data_counts(days_back: int = 360):
    """Debug endpoint to check total record counts and filtering"""
    try:
        from datetime import datetime, timedelta

        railway_db = RailwayDBConnection()

        # Get total count without any filters
        total_query = "SELECT COUNT(*) as total_records FROM joblog_ob"
        total_result = railway_db.query_data(total_query)
        total_records = (
            total_result.iloc[0]["total_records"] if not total_result.empty else 0
        )

        # Get count with date filter
        start_date = datetime.utcnow() - timedelta(days=days_back)
        date_filtered_query = """
        SELECT 
            COUNT(*) as date_filtered_records,
            COUNT(CASE WHEN EndTime LIKE '1969-12-31%' THEN 1 END) as open_jobs,
            COUNT(CASE WHEN EndTime NOT LIKE '1969-12-31%' THEN 1 END) as closed_jobs
        FROM joblog_ob 
        WHERE StartTime >= :start_date
        """
        date_result = railway_db.query_data(
            date_filtered_query, {"start_date": start_date}
        )

        # Get earliest and latest dates in the table
        date_range_query = """
        SELECT 
            MIN(StartTime) as earliest_date,
            MAX(StartTime) as latest_date,
            MIN(EndTime) as earliest_end_date,
            MAX(EndTime) as latest_end_date
        FROM joblog_ob
        """
        date_range_result = railway_db.query_data(date_range_query)

        result = {
            "total_records_in_database": int(total_records),
            "date_filter_days_back": days_back,
            "start_date_filter": start_date.isoformat(),
            "records_within_date_range": (
                int(date_result.iloc[0]["date_filtered_records"])
                if not date_result.empty
                else 0
            ),
            "open_jobs_in_range": (
                int(date_result.iloc[0]["open_jobs"]) if not date_result.empty else 0
            ),
            "closed_jobs_in_range": (
                int(date_result.iloc[0]["closed_jobs"]) if not date_result.empty else 0
            ),
            "data_date_range": {
                "earliest_start": (
                    str(date_range_result.iloc[0]["earliest_date"])
                    if not date_range_result.empty
                    else None
                ),
                "latest_start": (
                    str(date_range_result.iloc[0]["latest_date"])
                    if not date_range_result.empty
                    else None
                ),
                "earliest_end": (
                    str(date_range_result.iloc[0]["earliest_end_date"])
                    if not date_range_result.empty
                    else None
                ),
                "latest_end": (
                    str(date_range_result.iloc[0]["latest_end_date"])
                    if not date_range_result.empty
                    else None
                ),
            },
        }

        railway_db.close()
        return result

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Debug counts error: {str(e)}")
