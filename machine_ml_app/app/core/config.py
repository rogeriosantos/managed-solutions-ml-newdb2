from pydantic_settings import BaseSettings
from typing import List, Optional
import os

class Settings(BaseSettings):
    PROJECT_NAME: str = "CIMCO Machine Learning API"
    VERSION: str = "1.0.0"
    
    # Database
    DATABASE_URL: str = "sqlite:///./machine_data.db"
    DATABASE_URL_ASYNC: str = "sqlite+aiosqlite:///./machine_data.db"
    
    # Railway MySQL Database (CIMCO Data Source)
    RAILWAY_DB_HOST: str = "gondola.proxy.rlwy.net"
    RAILWAY_DB_PORT: int = 21632
    RAILWAY_DB_NAME: str = "railway"
    RAILWAY_DB_USER: str = "root" 
    RAILWAY_DB_PASSWORD: str = "DjYsEncznrHnsEKzAmDcHfJCvuoOoOuP"
    
    # Security
    SECRET_KEY: str = "your-secret-key-here"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    
    # CORS
    ALLOWED_HOSTS: List[str] = ["*"]
    
    # ML Model settings
    MODEL_PATH: str = "./models"
    RETRAIN_INTERVAL_HOURS: int = 24
    
    # Redis (for caching)
    REDIS_URL: str = "redis://localhost:6379"
    
    # Monitoring
    ENABLE_METRICS: bool = True
    LOG_LEVEL: str = "INFO"
    
    class Config:
        env_file = ".env"
        case_sensitive = True

settings = Settings()