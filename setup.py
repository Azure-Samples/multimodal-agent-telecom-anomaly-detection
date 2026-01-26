# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Setuptools configuration for experimentation_cli component.

Reads component requirements from its requirements.txt and exposes a console
script entry point `ads-eval`.
"""

from __future__ import annotations

from pathlib import Path
from setuptools import setup, find_packages

PACKAGE_NAME = "experimentation_cli"

root = Path(__file__).parent
req_path = root / "src" / PACKAGE_NAME / "requirements.txt"
# Fallback to package-level requirements if not found
if not req_path.exists():
    req_path = root / "src" / PACKAGE_NAME / "requirements.txt"

if req_path.exists():
    install_requires = [
        line.strip() for line in req_path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    ]
else:
    install_requires = []

setup(
    name=PACKAGE_NAME,
    version="0.0.1",
    description="Experimentation CLI for anomaly detection project",
    package_dir={"": "src/experimentation_cli/src"},
    packages=find_packages(where="src/experimentation_cli/src"),
    install_requires=install_requires,
    python_requires=">=3.10,<3.13",
    entry_points={
        "console_scripts": [
            "ads-eval=experimentation_cli.cli:main",
        ]
    },
    classifiers=[
        "Programming Language :: Python :: 3",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
    ],
    include_package_data=True,
)
