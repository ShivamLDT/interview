from datetime import datetime
from typing import Optional, Dict, Any
from sqlalchemy import Column, Integer, String, Text, DateTime, JSON, ForeignKey, Boolean
from sqlalchemy.orm import relationship, DeclarativeBase


class Base(DeclarativeBase):
    """Base class for all models."""
    pass


class Project(Base):
    """Project model."""
    __tablename__ = "projects"
    
    id = Column(Integer, primary_key=True)
    name = Column(String(255), nullable=False, unique=True)
    version = Column(String(50), nullable=False, default="1.0.0")
    config = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    # Relationships
    endpoints = relationship("Endpoint", back_populates="project", cascade="all, delete-orphan")
    test_results = relationship("TestResult", back_populates="project", cascade="all, delete-orphan")
    baselines = relationship("Baseline", back_populates="project", cascade="all, delete-orphan")


class Endpoint(Base):
    """API endpoint model."""
    __tablename__ = "endpoints"
    
    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    method = Column(String(10), nullable=False)  # GET, POST, etc.
    path = Column(String(500), nullable=False)
    full_url = Column(String(1000), nullable=False)
    request_schema = Column(JSON, nullable=True)
    response_schema = Column(JSON, nullable=True)
    discovered_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    last_tested_at = Column(DateTime, nullable=True)
    discovery_source = Column(String(50), nullable=True)  # static_analysis, semantic_search, http_probing, pattern_based
    discovery_metadata = Column(JSON, nullable=True)  # Additional metadata about discovery (confidence, file_path, etc.)
    
    # Relationships
    project = relationship("Project", back_populates="endpoints")
    test_results = relationship("TestResult", back_populates="endpoint", cascade="all, delete-orphan")


class TestResult(Base):
    """Test execution result model."""
    __tablename__ = "test_results"
    
    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    endpoint_id = Column(Integer, ForeignKey("endpoints.id"), nullable=True)
    test_type = Column(String(50), nullable=False)  # backend, frontend, fullstack
    test_name = Column(String(255), nullable=False)
    status = Column(String(20), nullable=False)  # passed, failed, error
    request_data = Column(JSON, nullable=True)
    response_data = Column(JSON, nullable=True)
    error_message = Column(Text, nullable=True)
    execution_time_ms = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    project = relationship("Project", back_populates="test_results")
    endpoint = relationship("Endpoint", back_populates="test_results")


class Baseline(Base):
    """Baseline snapshot model for regression testing."""
    __tablename__ = "baselines"
    
    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    baseline_type = Column(String(50), nullable=False)  # api_response, screenshot, dom_snapshot
    identifier = Column(String(255), nullable=False)  # endpoint path, route path, etc.
    data = Column(JSON, nullable=True)  # Response data, screenshot path, DOM snapshot
    hash = Column(String(64), nullable=True)  # Hash for quick comparison
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    
    # Relationships
    project = relationship("Project", back_populates="baselines")
