import os
from enum import Enum


class Config(Enum):
    DB_URI = os.getenv("DB_URI")
    DB_USER = os.getenv("DB_USER")
    DB_PASSWORD = os.getenv("DB_PASSWORD")
    DB_NAME = os.getenv("DB_NAME")
    SERVER_ENV = os.getenv("ENVIRONMENT")
    HOST = os.getenv("HOST", "127.0.0.1")
    PORT = os.getenv("PORT", "8080")
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
    LOG_FORMAT = os.getenv("LOG_FORMAT", "json")
