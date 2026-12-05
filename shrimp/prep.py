"""Builds the RePoE cache in a separate process:  python -m shrimp.prep"""
from .gamedata import load_game_data

if __name__ == "__main__":
    load_game_data()
