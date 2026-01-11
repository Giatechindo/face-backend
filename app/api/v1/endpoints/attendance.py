from fastapi import APIRouter, UploadFile, File, Form, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from datetime import datetime, date, timedelta
from typing import Optional

from app.db.base import get_session
from app.models.models import Employee, FaceEncoding, Attendance
from app.schemas.schemas import (
    ClockInResponse, ClockOutResponse, AttendanceRecord, AttendanceHistory
)
from app.services.face_service import face_service
from app.services.location_service import location_service
from app.core.config import settings

router = APIRouter()

@router.post("/clock-in", response_model=ClockInResponse)
async def clock_in(
    image: UploadFile = File(...),
    latitude: Optional[float] = Form(None),
    longitude: Optional[float] = Form(None),
    require_smile: bool = Form(False),
    db: AsyncSession = Depends(get_session)
):
    """
    Clock-in with face recognition.
    Identifies the employee from face and records attendance.
    """
    # Save uploaded image
    image_bytes = await image.read()
    image_path = face_service.save_image(image_bytes, "verifications")
    
    try:
        # Check liveness first
        if not face_service.is_live_face(image_path):
            face_service.cleanup_image(image_path)
            return ClockInResponse(
                success=False,
                message="Liveness check failed. Clock-in rejected.",
            )
            
        # Check emotion if required (Active Liveness)
        if require_smile:
            if not face_service.check_emotion(image_path, 'happy'):
                face_service.cleanup_image(image_path)
                return ClockInResponse(
                    success=False,
                    message="Liveness Check Failed: Please SMILE to verify you are human!",
                )

        # Detect face
        if not face_service.detect_face(image_path):
            face_service.cleanup_image(image_path)
            return ClockInResponse(
                success=False,
                message="No face detected. Please position your face clearly in the frame.",
            )
        
        # Extract embedding
        input_embedding = face_service.extract_embedding(image_path)
        if input_embedding is None:
            face_service.cleanup_image(image_path)
            return ClockInResponse(
                success=False,
                message="Failed to process face. Please try again.",
            )
        
        # Get all registered faces
        face_result = await db.execute(
            select(FaceEncoding, Employee)
            .join(Employee, FaceEncoding.employee_id == Employee.id)
            .where(Employee.is_active == True)
        )
        all_faces = face_result.all()
        
        if not all_faces:
            face_service.cleanup_image(image_path)
            return ClockInResponse(
                success=False,
                message="No registered employees in the system.",
            )
        
        # Find matching face
        best_match_employee = None
        best_confidence = 0.0
        
        for fe, emp in all_faces:
            stored_emb = face_service.json_to_embedding(fe.embedding)
            is_match, conf = face_service.verify_embedding(input_embedding, stored_emb)
            
            if is_match and conf > best_confidence:
                best_confidence = conf
                best_match_employee = emp
        
        if not best_match_employee:
            face_service.cleanup_image(image_path)
            return ClockInResponse(
                success=False,
                message="Face not recognized. Please register first or try again.",
                confidence=best_confidence,
            )
        
        # Check if already clocked in today
        today_start = datetime.combine(date.today(), datetime.min.time())
        today_end = datetime.combine(date.today(), datetime.max.time())
        
        existing_result = await db.execute(
            select(Attendance).where(
                and_(
                    Attendance.employee_id == best_match_employee.id,
                    Attendance.clock_in >= today_start,
                    Attendance.clock_in <= today_end,
                    Attendance.clock_out == None,
                )
            )
        )
        existing_attendance = existing_result.scalar_one_or_none()
        
        if existing_attendance:
            face_service.cleanup_image(image_path)
            return ClockInResponse(
                success=False,
                message=f"Already clocked in at {existing_attendance.clock_in.strftime('%H:%M')}. Please clock out first.",
                employee_id=best_match_employee.employee_id,
                employee_name=best_match_employee.full_name,
                clock_in_time=existing_attendance.clock_in,
            )
        
        # Validate location if provided
        is_in_range = True
        if latitude and longitude:
            is_in_range = location_service.is_within_range(
                latitude, longitude,
                settings.DEFAULT_OFFICE_LAT,
                settings.DEFAULT_OFFICE_LON,
                settings.ALLOWED_RADIUS_METERS
            )
        
        # Determine if late (example: after 9:00 AM)
        now = datetime.now()
        is_late = now.hour >= 9 and now.minute > 0
        
        # Create attendance record
        attendance = Attendance(
            employee_id=best_match_employee.id,
            clock_in=now,
            clock_in_lat=latitude,
            clock_in_lon=longitude,
            clock_in_confidence=best_confidence,
            clock_in_image=image_path,
            is_late=is_late,
            notes=None if is_in_range else "Outside allowed location",
        )
        db.add(attendance)
        await db.commit()
        
        return ClockInResponse(
            success=True,
            message="Clock-in successful!" + (" (Late)" if is_late else ""),
            employee_id=best_match_employee.employee_id,
            employee_name=best_match_employee.full_name,
            clock_in_time=now,
            confidence=best_confidence,
            is_late=is_late,
        )
        
    except Exception as e:
        face_service.cleanup_image(image_path)
        raise HTTPException(status_code=500, detail=f"Clock-in failed: {str(e)}")

@router.post("/clock-out", response_model=ClockOutResponse)
async def clock_out(
    image: UploadFile = File(...),
    latitude: Optional[float] = Form(None),
    longitude: Optional[float] = Form(None),
    db: AsyncSession = Depends(get_session)
):
    """
    Clock-out with face verification.
    """
    # Save uploaded image
    image_bytes = await image.read()
    image_path = face_service.save_image(image_bytes, "verifications")
    
    try:
        # Check liveness first
        if not face_service.is_live_face(image_path):
            face_service.cleanup_image(image_path)
            return ClockOutResponse(
                success=False,
                message="Liveness check failed. Clock-out rejected.",
            )

        # Detect and extract embedding
        if not face_service.detect_face(image_path):
            face_service.cleanup_image(image_path)
            return ClockOutResponse(
                success=False,
                message="No face detected.",
            )
        
        input_embedding = face_service.extract_embedding(image_path)
        if input_embedding is None:
            face_service.cleanup_image(image_path)
            return ClockOutResponse(
                success=False,
                message="Failed to process face.",
            )
        
        # Get all registered faces
        face_result = await db.execute(
            select(FaceEncoding, Employee)
            .join(Employee, FaceEncoding.employee_id == Employee.id)
            .where(Employee.is_active == True)
        )
        all_faces = face_result.all()
        
        # Find matching face
        best_match_employee = None
        best_confidence = 0.0
        
        for fe, emp in all_faces:
            stored_emb = face_service.json_to_embedding(fe.embedding)
            is_match, conf = face_service.verify_embedding(input_embedding, stored_emb)
            
            if is_match and conf > best_confidence:
                best_confidence = conf
                best_match_employee = emp
        
        if not best_match_employee:
            face_service.cleanup_image(image_path)
            return ClockOutResponse(
                success=False,
                message="Face not recognized.",
            )
        
        # Find today's open attendance record
        today_start = datetime.combine(date.today(), datetime.min.time())
        today_end = datetime.combine(date.today(), datetime.max.time())
        
        result = await db.execute(
            select(Attendance).where(
                and_(
                    Attendance.employee_id == best_match_employee.id,
                    Attendance.clock_in >= today_start,
                    Attendance.clock_in <= today_end,
                    Attendance.clock_out == None,
                )
            )
        )
        attendance = result.scalar_one_or_none()
        
        if not attendance:
            face_service.cleanup_image(image_path)
            return ClockOutResponse(
                success=False,
                message="No active clock-in found for today. Please clock in first.",
                employee_id=best_match_employee.employee_id,
                employee_name=best_match_employee.full_name,
            )
        
        # Update attendance record
        now = datetime.now()
        attendance.clock_out = now
        attendance.clock_out_lat = latitude
        attendance.clock_out_lon = longitude
        attendance.clock_out_confidence = best_confidence
        attendance.clock_out_image = image_path
        
        await db.commit()
        
        # Calculate total hours
        total_seconds = (now - attendance.clock_in).total_seconds()
        total_hours = total_seconds / 3600
        
        return ClockOutResponse(
            success=True,
            message="Clock-out successful!",
            employee_id=best_match_employee.employee_id,
            employee_name=best_match_employee.full_name,
            clock_in_time=attendance.clock_in,
            clock_out_time=now,
            total_hours=round(total_hours, 2),
            confidence=best_confidence,
        )
        
    except Exception as e:
        face_service.cleanup_image(image_path)
        raise HTTPException(status_code=500, detail=f"Clock-out failed: {str(e)}")

@router.get("/history/{employee_id}", response_model=AttendanceHistory)
async def get_attendance_history(
    employee_id: str,
    days: int = 30,
    db: AsyncSession = Depends(get_session)
):
    """Get attendance history for an employee."""
    # Find employee
    emp_result = await db.execute(
        select(Employee).where(Employee.employee_id == employee_id)
    )
    employee = emp_result.scalar_one_or_none()
    
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")
    
    # Get attendance records
    start_date = datetime.now() - timedelta(days=days)
    
    result = await db.execute(
        select(Attendance)
        .where(
            and_(
                Attendance.employee_id == employee.id,
                Attendance.clock_in >= start_date,
            )
        )
        .order_by(Attendance.clock_in.desc())
    )
    records = result.scalars().all()
    
    history = []
    for record in records:
        total_hours = None
        if record.clock_out:
            total_seconds = (record.clock_out - record.clock_in).total_seconds()
            total_hours = round(total_seconds / 3600, 2)
        
        history.append(AttendanceRecord(
            id=record.id,
            employee_id=employee.employee_id,
            employee_name=employee.full_name,
            clock_in=record.clock_in,
            clock_out=record.clock_out,
            total_hours=total_hours,
            is_late=record.is_late,
            clock_in_confidence=record.clock_in_confidence,
            clock_out_confidence=record.clock_out_confidence,
        ))
    
    return AttendanceHistory(records=history, total=len(history))

@router.get("/today")
async def get_today_summary(
    db: AsyncSession = Depends(get_session)
):
    """Get today's attendance summary for all employees."""
    today_start = datetime.combine(date.today(), datetime.min.time())
    today_end = datetime.combine(date.today(), datetime.max.time())
    
    result = await db.execute(
        select(Attendance, Employee)
        .join(Employee, Attendance.employee_id == Employee.id)
        .where(
            and_(
                Attendance.clock_in >= today_start,
                Attendance.clock_in <= today_end,
            )
        )
        .order_by(Attendance.clock_in.desc())
    )
    records = result.all()
    
    summary = {
        "date": date.today().isoformat(),
        "total_present": len(records),
        "total_late": sum(1 for r, _ in records if r.is_late),
        "attendances": [
            {
                "employee_id": emp.employee_id,
                "employee_name": emp.full_name,
                "clock_in": att.clock_in.isoformat(),
                "clock_out": att.clock_out.isoformat() if att.clock_out else None,
                "is_late": att.is_late,
            }
            for att, emp in records
        ]
    }
    
    return summary


@router.get("/status/{employee_id}")
async def get_today_status(
    employee_id: str,
    db: AsyncSession = Depends(get_session)
):
    """Get attendance status for today"""
    today = date.today()
    today_start = datetime.combine(today, datetime.min.time())
    today_end = datetime.combine(today, datetime.max.time())
    
    # Get Employee DB ID
    result = await db.execute(
        select(Employee).where(Employee.employee_id == employee_id)
    )
    employee = result.scalar_one_or_none()
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")

    # Check today's attendance - filter by clock_in date range
    result = await db.execute(
        select(Attendance).where(
            and_(
                Attendance.employee_id == employee.id,
                Attendance.clock_in >= today_start,
                Attendance.clock_in <= today_end,
            )
        )
    )
    attendance = result.scalar_one_or_none()
    
    return {
        "clock_in_time": attendance.clock_in.isoformat() if attendance else None,
        "clock_out_time": attendance.clock_out.isoformat() if attendance and attendance.clock_out else None,
        "is_clocked_in": attendance is not None and attendance.clock_out is None
    }

