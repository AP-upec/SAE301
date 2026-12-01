from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from config import Config

# Un seul moteur pour toute l'application
database_url = Config.db_url()
engine = create_engine(database_url, pool_recycle=3600, pool_pre_ping=True) if database_url else None

# Fabrique de sessions ; chaque requête HTTP utilisera sa propre session
Session = sessionmaker(bind=engine)