import os
from dotenv import load_dotenv
from sqlalchemy.engine import URL

load_dotenv()

class Config:
    """Configuration de l'application."""
    DB_USER = os.getenv("DB_USER")
    DB_PASSWORD = os.getenv("DB_PASSWORD")
    DB_HOST = os.getenv("DB_HOST")
    DB_NAME = os.getenv("DB_NAME")
    DB_PORT = os.getenv("DB_PORT", "3306")
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret")
    
    @classmethod
    def db_url(cls):
        """Construit l'URL MySQL, ou retourne None si la configuration est incomplète."""
        if any(value is None for value in (cls.DB_USER, cls.DB_PASSWORD, cls.DB_HOST, cls.DB_NAME)):
            return None

        return URL.create(
            "mysql+pymysql",
            username=cls.DB_USER,
            password=cls.DB_PASSWORD,
            host=cls.DB_HOST,
            port=int(cls.DB_PORT or "3306"),
            database=cls.DB_NAME,
        )