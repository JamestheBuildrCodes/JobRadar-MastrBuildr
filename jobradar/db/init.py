from jobradar.db.models import Base
from jobradar.db.session import engine

def init_db():
    Base.metadata.create_all(bind=engine)
