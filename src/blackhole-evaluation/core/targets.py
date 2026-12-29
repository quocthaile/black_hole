"""Identities shared by the offline evaluator and the capture adapters."""
from pathlib import Path

B2_TARGET = "BlackHole3D_fixed_step_dp5"
B2_SOURCE = Path("src/fixed_step_dp5")
FRAME_SCHEMA = "manual-frame-v2"
GPU_SCOPE = "gl_command_v1"
GPU_STAGES = ("grid", "compute", "quad")
