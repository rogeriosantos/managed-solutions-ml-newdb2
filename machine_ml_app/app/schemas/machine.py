from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime

class MachineBase(BaseModel):
    name: str = Field(..., description="Machine name")
    machine_type: str = Field(..., description="Type of machine")
    location: Optional[str] = Field(None, description="Machine location")

class MachineCreate(MachineBase):
    pass

class MachineResponse(MachineBase):
    id: int
    created_at: datetime
    
    class Config:
        from_attributes = True

class DowntimeDataBase(BaseModel):
    setup_time: int = Field(0, description="Setup time in seconds")
    waiting_setup_time: int = Field(0, description="Waiting setup time in seconds")
    not_feeding_time: int = Field(0, description="Not feeding time in seconds")
    adjustment_time: int = Field(0, description="Adjustment time in seconds")
    dressing_time: int = Field(0, description="Dressing time in seconds")
    tooling_time: int = Field(0, description="Tooling time in seconds")
    engineering_time: int = Field(0, description="Engineering time in seconds")
    maintenance_time: int = Field(0, description="Maintenance time in seconds")
    buy_in_time: int = Field(0, description="Buy in time in seconds")
    break_shift_change_time: int = Field(0, description="Break/shift change time in seconds")
    idle_time: int = Field(0, description="Idle time in seconds")

class DowntimeDataCreate(DowntimeDataBase):
    machine_id: int
    job_id: Optional[str] = None
    operator_id: Optional[int] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)

class DowntimeDataResponse(DowntimeDataBase):
    id: int
    machine_id: int
    job_id: Optional[str]
    operator_id: Optional[int]
    timestamp: datetime
    total_downtime: int
    
    class Config:
        from_attributes = True

class JobBase(BaseModel):
    job_number: str = Field(..., description="Job number/identifier")
    part_number: Optional[str] = Field(None, description="Part number being produced")
    start_time: datetime
    end_time: Optional[datetime] = None
    status: str = Field("running", description="Job status")

class JobCreate(JobBase):
    machine_id: int

class JobResponse(JobBase):
    id: int
    machine_id: int
    created_at: datetime
    
    class Config:
        from_attributes = True

class OperatorBase(BaseModel):
    name: str = Field(..., description="Operator name")
    employee_id: str = Field(..., description="Employee ID")
    department: Optional[str] = Field(None, description="Department")

class OperatorCreate(OperatorBase):
    pass

class OperatorResponse(OperatorBase):
    id: int
    created_at: datetime
    
    class Config:
        from_attributes = True