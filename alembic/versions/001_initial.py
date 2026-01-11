"""Initial migration - creates employees, face_encodings, and attendances tables with UUID

Revision ID: 001
Create Date: 2026-01-10
Updated: 2026-01-11 - Changed to UUID primary keys
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '001_initial'
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    # Enable UUID extension for PostgreSQL
    op.execute('CREATE EXTENSION IF NOT EXISTS "uuid-ossp"')
    
    # Create employees table with UUID
    op.create_table(
        'employees',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text('uuid_generate_v4()'), index=True),
        sa.Column('employee_id', sa.String(50), unique=True, nullable=False, index=True),
        sa.Column('full_name', sa.String(100), nullable=False),
        sa.Column('email', sa.String(100), unique=True, index=True, nullable=True),
        sa.Column('department', sa.String(100), nullable=True),
        sa.Column('position', sa.String(100), nullable=True),
        sa.Column('is_active', sa.Boolean(), default=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), onupdate=sa.func.now(), nullable=True),
    )
    
    # Create face_encodings table with UUID
    op.create_table(
        'face_encodings',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text('uuid_generate_v4()'), index=True),
        sa.Column('employee_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('employees.id', ondelete='CASCADE'), nullable=False),
        sa.Column('embedding', sa.Text(), nullable=False),
        sa.Column('image_path', sa.String(255), nullable=False),
        sa.Column('model_name', sa.String(50), default='Facenet512'),
        sa.Column('is_primary', sa.Boolean(), default=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    
    # Create attendances table with UUID
    op.create_table(
        'attendances',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text('uuid_generate_v4()'), index=True),
        sa.Column('employee_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('employees.id', ondelete='CASCADE'), nullable=False),
        sa.Column('clock_in', sa.DateTime(timezone=True), nullable=False),
        sa.Column('clock_out', sa.DateTime(timezone=True), nullable=True),
        sa.Column('clock_in_lat', sa.Float(), nullable=True),
        sa.Column('clock_in_lon', sa.Float(), nullable=True),
        sa.Column('clock_out_lat', sa.Float(), nullable=True),
        sa.Column('clock_out_lon', sa.Float(), nullable=True),
        sa.Column('clock_in_confidence', sa.Float(), nullable=True),
        sa.Column('clock_out_confidence', sa.Float(), nullable=True),
        sa.Column('clock_in_image', sa.String(255), nullable=True),
        sa.Column('clock_out_image', sa.String(255), nullable=True),
        sa.Column('is_late', sa.Boolean(), default=False),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    
    # Create indexes for foreign keys
    op.create_index('ix_face_encodings_employee_id', 'face_encodings', ['employee_id'])
    op.create_index('ix_attendances_employee_id', 'attendances', ['employee_id'])
    op.create_index('ix_attendances_clock_in', 'attendances', ['clock_in'])

def downgrade():
    op.drop_table('attendances')
    op.drop_table('face_encodings')
    op.drop_table('employees')

