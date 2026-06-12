"""
ANN-MPC Motion Cueing Algorithm System
=======================================
A modular ANN-based Model Predictive Control system for driving simulator
motion cueing, with LaTeX-defined cost functions and publication-quality
evaluation metrics.

Modules:
    - data_pipeline: CSV loading, preprocessing, augmentation
    - ann_model: MLP architecture for state/control prediction
    - cost_function: Configurable loss functions (LaTeX-parseable)
    - latex_parser: LaTeX → SymPy → PyTorch conversion
    - evaluation: RMSE, False Cue metrics
    - visualization: Time-series plots, bar charts, comparison figures
    - utils: Symbol tables, state-space matrices, helpers
"""

__version__ = "1.0.0"
__author__ = "ANN-MPC Team"
