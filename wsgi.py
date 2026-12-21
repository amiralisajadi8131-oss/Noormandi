"""WSGI entry point. Configure environment before importing the application."""
from app import create_app
app = create_app()
