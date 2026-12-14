"""Flask extension singletons.

MongoDB is accessed through :mod:`app.db`; only CORS and JWT are registered as
classic Flask extensions here.
"""
from flask_cors import CORS
from flask_jwt_extended import JWTManager

cors = CORS()
jwt = JWTManager()
