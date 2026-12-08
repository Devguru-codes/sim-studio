"""The simulation's sound table, importable without the engine (render side)."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "sim"))
from sound import SOUND  # noqa: E402,F401
