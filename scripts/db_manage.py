#!/usr/bin/env python3
"""
FaceLock Database Management Script

Commands:
    python scripts/db_manage.py fresh      - Drop all tables and recreate
    python scripts/db_manage.py seed       - Seed database with sample data
    python scripts/db_manage.py fresh-seed - Fresh migration + seed
    python scripts/db_manage.py status     - Show current migration status
"""

import asyncio
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from datetime import datetime, timedelta
import random

from app.core.config import settings
from app.db.base import Base
from app.models.models import Employee, FaceEncoding, Attendance


# Sample data for seeding
SAMPLE_EMPLOYEES = [
    {
        "employee_id": "EMP001",
        "full_name": "Budi Santoso",
        "email": "budi.santoso@company.com",
        "department": "Engineering",
        "position": "Senior Developer",
    },
    {
        "employee_id": "EMP002",
        "full_name": "Siti Rahayu",
        "email": "siti.rahayu@company.com",
        "department": "HR",
        "position": "HR Manager",
    },
    {
        "employee_id": "EMP003",
        "full_name": "Ahmad Wijaya",
        "email": "ahmad.wijaya@company.com",
        "department": "Finance",
        "position": "Financial Analyst",
    },
    {
        "employee_id": "EMP004",
        "full_name": "Dewi Lestari",
        "email": "dewi.lestari@company.com",
        "department": "Marketing",
        "position": "Marketing Lead",
    },
    {
        "employee_id": "EMP005",
        "full_name": "Rudi Hermawan",
        "email": "rudi.hermawan@company.com",
        "department": "Engineering",
        "position": "DevOps Engineer",
    },
]


async def get_engine():
    """Create async engine"""
    return create_async_engine(settings.DATABASE_URL, echo=False)


async def drop_all_tables(engine):
    """Drop all tables"""
    async with engine.begin() as conn:
        # Drop tables in correct order (due to foreign keys)
        await conn.execute(text("DROP TABLE IF EXISTS attendances CASCADE"))
        await conn.execute(text("DROP TABLE IF EXISTS face_encodings CASCADE"))
        await conn.execute(text("DROP TABLE IF EXISTS employees CASCADE"))
        await conn.execute(text("DROP TABLE IF EXISTS alembic_version CASCADE"))
        print("✓ All tables dropped")


async def create_all_tables(engine):
    """Create all tables from models"""
    async with engine.begin() as conn:
        # Enable UUID extension
        await conn.execute(text('CREATE EXTENSION IF NOT EXISTS "uuid-ossp"'))
        await conn.run_sync(Base.metadata.create_all)
        print("✓ All tables created with UUID primary keys")


async def seed_employees(session: AsyncSession):
    """Seed sample employees"""
    for emp_data in SAMPLE_EMPLOYEES:
        employee = Employee(**emp_data)
        session.add(employee)
    
    await session.commit()
    print(f"✓ Seeded {len(SAMPLE_EMPLOYEES)} employees")


async def seed_attendances(session: AsyncSession):
    """Seed sample attendance records"""
    # Get all employees
    from sqlalchemy import select
    result = await session.execute(select(Employee))
    employees = result.scalars().all()
    
    if not employees:
        print("⚠ No employees to seed attendances")
        return
    
    attendance_count = 0
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    
    for employee in employees:
        # Create attendance for last 7 days
        for days_ago in range(7):
            date = today - timedelta(days=days_ago)
            
            # Skip weekends (Saturday=5, Sunday=6)
            if date.weekday() >= 5:
                continue
            
            # Random clock-in time between 8:30 - 9:30
            clock_in_hour = 8
            clock_in_minute = random.randint(30, 59) if random.random() > 0.3 else random.randint(0, 29)
            if random.random() > 0.7:  # 30% chance of being late
                clock_in_hour = 9
                clock_in_minute = random.randint(1, 30)
            
            clock_in = date.replace(hour=clock_in_hour, minute=clock_in_minute)
            
            # Skip today's attendance for some employees
            if days_ago == 0 and random.random() > 0.5:
                continue
            
            # Clock out (except for today)
            clock_out = None
            if days_ago > 0:
                clock_out = date.replace(
                    hour=random.randint(17, 19),
                    minute=random.randint(0, 59)
                )
            
            attendance = Attendance(
                employee_id=employee.id,
                clock_in=clock_in,
                clock_out=clock_out,
                clock_in_lat=-6.2088 + random.uniform(-0.01, 0.01),
                clock_in_lon=106.8456 + random.uniform(-0.01, 0.01),
                clock_out_lat=-6.2088 + random.uniform(-0.01, 0.01) if clock_out else None,
                clock_out_lon=106.8456 + random.uniform(-0.01, 0.01) if clock_out else None,
                clock_in_confidence=random.uniform(0.85, 0.99),
                clock_out_confidence=random.uniform(0.85, 0.99) if clock_out else None,
                is_late=clock_in_hour >= 9,
            )
            session.add(attendance)
            attendance_count += 1
    
    await session.commit()
    print(f"✓ Seeded {attendance_count} attendance records")


async def migrate_fresh():
    """Drop and recreate all tables"""
    print("\n🔄 Starting fresh migration...")
    print("=" * 50)
    
    engine = await get_engine()
    
    try:
        await drop_all_tables(engine)
        await create_all_tables(engine)
        print("=" * 50)
        print("✅ Fresh migration completed!\n")
    finally:
        await engine.dispose()


async def seed_database():
    """Seed database with sample data"""
    print("\n🌱 Seeding database...")
    print("=" * 50)
    
    engine = await get_engine()
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    try:
        async with async_session() as session:
            await seed_employees(session)
            await seed_attendances(session)
        
        print("=" * 50)
        print("✅ Seeding completed!\n")
    finally:
        await engine.dispose()


async def show_status():
    """Show database status"""
    print("\n📊 Database Status")
    print("=" * 50)
    
    engine = await get_engine()
    
    try:
        async with engine.connect() as conn:
            # Check tables
            result = await conn.execute(text("""
                SELECT table_name 
                FROM information_schema.tables 
                WHERE table_schema = 'public'
                ORDER BY table_name
            """))
            tables = result.fetchall()
            
            print(f"Tables: {len(tables)}")
            for table in tables:
                # Count rows
                count_result = await conn.execute(text(f"SELECT COUNT(*) FROM {table[0]}"))
                count = count_result.scalar()
                print(f"  - {table[0]}: {count} rows")
            
            # Check for UUID columns
            result = await conn.execute(text("""
                SELECT column_name, data_type, table_name
                FROM information_schema.columns 
                WHERE table_schema = 'public' 
                AND column_name = 'id'
            """))
            id_types = result.fetchall()
            
            print("\nID Column Types:")
            for col in id_types:
                print(f"  - {col[2]}.{col[0]}: {col[1]}")
        
        print("=" * 50)
    finally:
        await engine.dispose()


def print_usage():
    """Print usage information"""
    print(__doc__)


async def main():
    if len(sys.argv) < 2:
        print_usage()
        sys.exit(1)
    
    command = sys.argv[1].lower()
    
    if command == "fresh":
        await migrate_fresh()
    elif command == "seed":
        await seed_database()
    elif command == "fresh-seed":
        await migrate_fresh()
        await seed_database()
    elif command == "status":
        await show_status()
    else:
        print(f"Unknown command: {command}")
        print_usage()
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
