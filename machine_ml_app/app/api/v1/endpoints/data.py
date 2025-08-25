from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy.orm import Session
from typing import List
from app.core.database import get_db
from app.schemas.machine import (
    MachineCreate, MachineResponse,
    DowntimeDataCreate, DowntimeDataResponse,
    JobCreate, JobResponse,
    OperatorCreate, OperatorResponse
)
from app.crud import machine as crud
import pandas as pd
import io
from datetime import datetime

router = APIRouter()

@router.post("/machines/", response_model=MachineResponse)
async def create_machine(machine: MachineCreate, db: Session = Depends(get_db)):
    """Create a new machine record"""
    try:
        # Check if machine already exists
        existing_machine = crud.get_machine_by_name(db, machine.name)
        if existing_machine:
            raise HTTPException(status_code=400, detail="Machine with this name already exists")
        
        db_machine = crud.create_machine(db, machine)
        return db_machine
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error creating machine: {str(e)}")

@router.get("/machines/", response_model=List[MachineResponse])
async def get_machines(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    """Get all machines"""
    try:
        machines = crud.get_machines(db, skip=skip, limit=limit)
        return machines
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving machines: {str(e)}")

@router.get("/machines/{machine_id}", response_model=MachineResponse)
async def get_machine(machine_id: int, db: Session = Depends(get_db)):
    """Get a specific machine by ID"""
    try:
        machine = crud.get_machine(db, machine_id)
        if not machine:
            raise HTTPException(status_code=404, detail="Machine not found")
        return machine
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving machine: {str(e)}")

@router.post("/downtime/", response_model=DowntimeDataResponse)
async def create_downtime_record(downtime: DowntimeDataCreate, db: Session = Depends(get_db)):
    """Create a new downtime record"""
    try:
        # Verify machine exists
        machine = crud.get_machine(db, downtime.machine_id)
        if not machine:
            raise HTTPException(status_code=404, detail="Machine not found")
        
        db_downtime = crud.create_downtime_record(db, downtime)
        return db_downtime
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error creating downtime record: {str(e)}")

@router.post("/downtime/batch/")
async def upload_downtime_batch(file: UploadFile = File(...), db: Session = Depends(get_db)):
    """Upload batch downtime data from CSV file"""
    if not file.filename.endswith('.csv'):
        raise HTTPException(status_code=400, detail="Only CSV files are supported")
    
    try:
        contents = await file.read()
        df = pd.read_csv(io.StringIO(contents.decode('utf-8')))
        
        # Validate required columns
        required_cols = [
            'SetupTime', 'WaitingSetupTime', 'NotFeedingTime', 
            'AdjustmentTime', 'DressingTime', 'ToolingTime',
            'EngineeringTime', 'MaintenanceTime', 'BuyInTime',
            'BreakShiftChangeTime', 'IdleTime'
        ]
        
        missing_cols = [col for col in required_cols if col not in df.columns]
        if missing_cols:
            raise HTTPException(
                status_code=400, 
                detail=f"Missing required columns: {missing_cols}"
            )
        
        # Process and store data
        processed_count = 0
        errors = []
        
        for index, row in df.iterrows():
            try:
                # Assume machine_id is provided or use a default machine
                machine_id = row.get('machine_id', 1)  # Default to machine 1 if not specified
                
                downtime_data = DowntimeDataCreate(
                    machine_id=machine_id,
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
                    timestamp=datetime.utcnow()
                )
                
                crud.create_downtime_record(db, downtime_data)
                processed_count += 1
                
            except Exception as e:
                errors.append(f"Row {index + 1}: {str(e)}")
        
        return {
            "message": f"Successfully processed {processed_count} records",
            "records_count": processed_count,
            "file_name": file.filename,
            "errors": errors[:10] if errors else []  # Return first 10 errors
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error processing file: {str(e)}")

@router.post("/jobs/", response_model=JobResponse)
async def create_job(job: JobCreate, db: Session = Depends(get_db)):
    """Create a new job record"""
    try:
        # Verify machine exists
        machine = crud.get_machine(db, job.machine_id)
        if not machine:
            raise HTTPException(status_code=404, detail="Machine not found")
        
        db_job = crud.create_job(db, job)
        return db_job
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error creating job: {str(e)}")

@router.get("/jobs/{machine_id}", response_model=List[JobResponse])
async def get_machine_jobs(machine_id: int, skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    """Get jobs for a specific machine"""
    try:
        jobs = crud.get_jobs_by_machine(db, machine_id, skip=skip, limit=limit)
        return jobs
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving jobs: {str(e)}")

@router.post("/operators/", response_model=OperatorResponse)
async def create_operator(operator: OperatorCreate, db: Session = Depends(get_db)):
    """Create a new operator record"""
    try:
        # Check if operator already exists
        existing_operator = crud.get_operator_by_employee_id(db, operator.employee_id)
        if existing_operator:
            raise HTTPException(status_code=400, detail="Operator with this employee ID already exists")
        
        db_operator = crud.create_operator(db, operator)
        return db_operator
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error creating operator: {str(e)}")

@router.get("/operators/", response_model=List[OperatorResponse])
async def get_operators(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    """Get all operators"""
    try:
        operators = crud.get_operators(db, skip=skip, limit=limit)
        return operators
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving operators: {str(e)}")

@router.get("/downtime/{machine_id}", response_model=List[DowntimeDataResponse])
async def get_machine_downtime(
    machine_id: int, 
    start_date: datetime = None,
    end_date: datetime = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """Get downtime records for a specific machine"""
    try:
        # Verify machine exists
        machine = crud.get_machine(db, machine_id)
        if not machine:
            raise HTTPException(status_code=404, detail="Machine not found")
        
        records = crud.get_machine_downtime_records(
            db, machine_id, start_date, end_date, skip, limit
        )
        return records
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving downtime records: {str(e)}")

@router.get("/efficiency/{machine_id}")
async def get_machine_efficiency_stats(
    machine_id: int,
    start_date: datetime = None,
    end_date: datetime = None,
    db: Session = Depends(get_db)
):
    """Get efficiency statistics for a machine"""
    try:
        # Verify machine exists
        machine = crud.get_machine(db, machine_id)
        if not machine:
            raise HTTPException(status_code=404, detail="Machine not found")
        
        stats = crud.get_machine_efficiency_stats(db, machine_id, start_date, end_date)
        return stats
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error calculating efficiency stats: {str(e)}")