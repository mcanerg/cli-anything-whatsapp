"""Build the Python CLI and its locked, bundled Node backend sources."""
from pathlib import Path
from setuptools import find_namespace_packages, setup

ROOT = Path(__file__).parent
setup(
    name="cli-anything-whatsapp",
    version="2.0.0",
    description="Standalone WhatsApp linked-device CLI with durable send receipts",
    url="https://github.com/mcanerg/cli-anything-whatsapp",
    project_urls={"Issues": "https://github.com/mcanerg/cli-anything-whatsapp/issues"},
    long_description=(ROOT / "cli_anything/whatsapp/README.md").read_text(encoding="utf-8"),
    long_description_content_type="text/markdown",
    author="CLI-Anything Contributors",
    license="Apache-2.0",
    packages=find_namespace_packages(include=["cli_anything.*"], exclude=["*.tests", "*.tests.*", "*.bridge", "*.bridge.*", "*.__pycache__", "*.skills"]),
    python_requires=">=3.10",
    install_requires=["click>=8.1,<9", "prompt-toolkit>=3.0,<4", "filelock>=3.16,<4", "platformdirs>=4,<5"],
    extras_require={"test": ["pytest>=8,<10", "build>=1,<2", "twine>=6,<7"]},
    package_data={"cli_anything.whatsapp": ["skills/*.md", "README.md", "bridge/*.mjs", "bridge/*.json"]},
    include_package_data=False,
    entry_points={"console_scripts": ["cli-anything-whatsapp=cli_anything.whatsapp.whatsapp_cli:main"]},
    classifiers=["Development Status :: 4 - Beta", "Environment :: Console",
                 "Operating System :: OS Independent", "Programming Language :: Python :: 3"],
)
