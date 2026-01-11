from pydantic import BaseModel, EmailStr
from typing import Optional, List
from datetime import datetime
from uuid import UUID

# ==================== Employee Schemas ====================

class EmployeeCreate(BaseModel):
    employee_id: str
    full_name: str
    email: Optional[EmailStr] = None
    department: Optional[str] = None
    position: Optional[str] = None

class EmployeeResponse(BaseModel):
    id: UUID
    employee_id: str
    full_name: str
    email: Optional[str] = None
    department: Optional[str] = None
    position: Optional[str] = None
    is_active: bool
    created_at: datetime
    has_face_registered: bool = False
    
    class Config:
        from_attributes = True

class EmployeeList(BaseModel):
    employees: List[EmployeeResponse]
    total: int

# ==================== Face Registration Schemas ====================

class FaceRegisterRequest(BaseModel):
    employee_id: str
    # Image will be sent as file, not in body

class FaceRegisterResponse(BaseModel):
    success: bool
    message: str
    employee_id: str
    face_encoding_id: Optional[UUID] = None

class FaceVerifyRequest(BaseModel):
    employee_id: Optional[str] = None  # If None, will search all employees
    # Image will be sent as file

class FaceVerifyResponse(BaseModel):
    success: bool
    verified: bool
    employee_id: Optional[str] = None
    employee_name: Optional[str] = None
    confidence: float
    message: str

# ==================== Attendance Schemas ====================

class ClockInRequest(BaseModel):
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    # Face image will be sent as file

class ClockInResponse(BaseModel):
    success: bool
    message: str
    employee_id: Optional[str] = None
    employee_name: Optional[str] = None
    clock_in_time: Optional[datetime] = None
    confidence: Optional[float] = None
    is_late: bool = False

class ClockOutRequest(BaseModel):
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    # Face image will be sent as file

class ClockOutResponse(BaseModel):
    success: bool
    message: str
    employee_id: Optional[str] = None
    employee_name: Optional[str] = None
    clock_in_time: Optional[datetime] = None
    clock_out_time: Optional[datetime] = None
    total_hours: Optional[float] = None
    confidence: Optional[float] = None

class AttendanceRecord(BaseModel):
    id: UUID
    employee_id: str
    employee_name: str
    clock_in: datetime
    clock_out: Optional[datetime] = None
    total_hours: Optional[float] = None
    is_late: bool
    clock_in_confidence: Optional[float] = None
    clock_out_confidence: Optional[float] = None
    
    class Config:
        from_attributes = True

class AttendanceHistory(BaseModel):
    records: List[AttendanceRecord]
    total: int
