import os 
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from .config import Config
from dotenv import load_dotenv
from flask_wtf.csrf import CSRFProtect
from flask_migrate import Migrate
    
load_dotenv()

db = SQLAlchemy()
csrf = CSRFProtect()
migrate = Migrate()

def create_app(test_config=None):

    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(Config)

    db.init_app(app)
    migrate.init_app(app, db)
    csrf.init_app(app)

    from . import models
    from .main import main as main_blueprint
    app.register_blueprint(main_blueprint)

    return app