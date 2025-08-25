from sqlalchemy.orm import Session
from sqlalchemy import and_, func, desc
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
from app.models.database import Machine, DowntimeRecord, Job, Operator
from app.schemas.machine import (
    MachineCreate, DowntimeDataCreate, JobCreate, OperatorCreate
)

def create_machine(db: Session, machine: MachineCreate) -> Machine:
    db_machine = Machine(
        name=machine.name,
        machine_type=machine.machine_type,
        location=machine.location
    )
    db.add(db_machine)
    db.commit()
    db.refresh(db_machine)
    return db_machine

def get_machine(db: Session, machine_id: int) -> Optional[Machine]:
    return db.query(Machine).filter(Machine.id == machine_id).first()

def get_machines(db: Session, skip: int = 0, limit: int = 100) -> List[Machine]:
    return db.query(Machine).offset(skip).limit(limit).all()

def get_machine_by_name(db: Session, name: str) -> Optional[Machine]:
    return db.query(Machine).filter(Machine.name == name).first()

def update_machine(db: Session, machine_id: int, machine_update: Dict[str, Any]) -> Optional[Machine]:
    db_machine = db.query(Machine).filter(Machine.id == machine_id).first()
    if db_machine:
        for key, value in machine_update.items():
            setattr(db_machine, key, value)
        db_machine.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(db_machine)
    return db_machine

def delete_machine(db: Session, machine_id: int) -> bool:
    db_machine = db.query(Machine).filter(Machine.id == machine_id).first()
    if db_machine:
        db.delete(db_machine)
        db.commit()
        return True
    return False

def create_downtime_record(db: Session, downtime: DowntimeDataCreate) -> DowntimeRecord:
    total_downtime = (
        downtime.setup_time + downtime.waiting_setup_time + downtime.not_feeding_time +
        downtime.adjustment_time + downtime.dressing_time + downtime.tooling_time +
        downtime.engineering_time + downtime.maintenance_time + downtime.buy_in_time +
        downtime.break_shift_change_time + downtime.idle_time
    )
    
    db_downtime = DowntimeRecord(
        machine_id=downtime.machine_id,
        job_id=downtime.job_id,
        operator_id=downtime.operator_id,
        setup_time=downtime.setup_time,
        waiting_setup_time=downtime.waiting_setup_time,
        not_feeding_time=downtime.not_feeding_time,
        adjustment_time=downtime.adjustment_time,
        dressing_time=downtime.dressing_time,
        tooling_time=downtime.tooling_time,
        engineering_time=downtime.engineering_time,
        maintenance_time=downtime.maintenance_time,
        buy_in_time=downtime.buy_in_time,
        break_shift_change_time=downtime.break_shift_change_time,
        idle_time=downtime.idle_time,
        total_downtime=total_downtime,
        timestamp=downtime.timestamp
    )
    db.add(db_downtime)
    db.commit()
    db.refresh(db_downtime)
    return db_downtime

def get_machine_downtime_records(
    db: Session, 
    machine_id: int, 
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    skip: int = 0,
    limit: int = 100
) -> List[DowntimeRecord]:
    query = db.query(DowntimeRecord).filter(DowntimeRecord.machine_id == machine_id)
    
    if start_date:
        query = query.filter(DowntimeRecord.timestamp >= start_date)
    if end_date:
        query = query.filter(DowntimeRecord.timestamp <= end_date)
    
    return query.order_by(desc(DowntimeRecord.timestamp)).offset(skip).limit(limit).all()

def get_machine_efficiency_stats(
    db: Session,
    machine_id: int,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None
) -> Dict[str, Any]:
    query = db.query(DowntimeRecord).filter(DowntimeRecord.machine_id == machine_id)
    
    if start_date:
        query = query.filter(DowntimeRecord.timestamp >= start_date)
    if end_date:
        query = query.filter(DowntimeRecord.timestamp <= end_date)
    
    records = query.all()
    
    if not records:
        return {
            "total_records": 0,
            "total_downtime": 0,
            "average_downtime": 0,
            "downtime_breakdown": {}
        }
    
    total_downtime = sum(record.total_downtime for record in records)
    downtime_categories = {
        "setup_time": sum(r.setup_time for r in records),
        "waiting_setup_time": sum(r.waiting_setup_time for r in records),
        "not_feeding_time": sum(r.not_feeding_time for r in records),
        "adjustment_time": sum(r.adjustment_time for r in records),
        "dressing_time": sum(r.dressing_time for r in records),
        "tooling_time": sum(r.tooling_time for r in records),
        "engineering_time": sum(r.engineering_time for r in records),
        "maintenance_time": sum(r.maintenance_time for r in records),
        "buy_in_time": sum(r.buy_in_time for r in records),
        "break_shift_change_time": sum(r.break_shift_change_time for r in records),
        "idle_time": sum(r.idle_time for r in records)
    }
    
    return {
        "total_records": len(records),
        "total_downtime": total_downtime,
        "average_downtime": total_downtime / len(records) if records else 0,
        "downtime_breakdown": downtime_categories
    }

def create_job(db: Session, job: JobCreate) -> Job:
    db_job = Job(
        job_number=job.job_number,
        part_number=job.part_number,
        machine_id=job.machine_id,
        start_time=job.start_time,
        end_time=job.end_time,
        status=job.status
    )
    db.add(db_job)
    db.commit()
    db.refresh(db_job)
    return db_job

def get_job(db: Session, job_id: int) -> Optional[Job]:
    return db.query(Job).filter(Job.id == job_id).first()

def get_jobs_by_machine(db: Session, machine_id: int, skip: int = 0, limit: int = 100) -> List[Job]:
    return db.query(Job).filter(Job.machine_id == machine_id).offset(skip).limit(limit).all()

def create_operator(db: Session, operator: OperatorCreate) -> Operator:
    db_operator = Operator(
        name=operator.name,
        employee_id=operator.employee_id,
        department=operator.department
    )
    db.add(db_operator)
    db.commit()
    db.refresh(db_operator)
    return db_operator

def get_operator(db: Session, operator_id: int) -> Optional[Operator]:
    return db.query(Operator).filter(Operator.id == operator_id).first()

def get_operator_by_employee_id(db: Session, employee_id: str) -> Optional[Operator]:
    return db.query(Operator).filter(Operator.employee_id == employee_id).first()

def get_operators(db: Session, skip: int = 0, limit: int = 100) -> List[Operator]:
    return db.query(Operator).offset(skip).limit(limit).all()