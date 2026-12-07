"""Vercel entry point for the MyoAssist Flask application."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "myoassist"))
from myoassist.app import app
