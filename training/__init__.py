"""Learns which hours Surfline would rate green, from the ratings you collected.

    python -m training                    compare the models on your ratings
    python -m training --save boosting    also save one, trained on every date
    python -m training --synthetic        try the code on invented data. Never saves a model.

The web page doesn't use a trained model yet. It still shows the rough estimate.
"""
