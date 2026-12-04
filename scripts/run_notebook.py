"""Execute the notebook in a fresh kernel and update the PDF report."""

import json
import os
from pathlib import Path
import sys
import subprocess
import asyncio

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / ".work"
os.environ.setdefault("MPLCONFIGDIR", str(WORK / "matplotlib"))
os.environ.setdefault("JUPYTER_RUNTIME_DIR", str(WORK / "jupyter-runtime"))
os.environ.setdefault("IPYTHONDIR", str(WORK / "ipython"))
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

import nbformat
from nbclient import NotebookClient


def main():
    # This project-local kernelspec chooses the running interpreter, without
    # installing/changing a global Jupyter kernel or requiring an active server.
    kernel_root = WORK / "jupyter"
    kernel_dir = kernel_root / "kernels/carsharing-analysis"
    kernel_dir.mkdir(parents=True, exist_ok=True)
    (kernel_dir / "kernel.json").write_text(json.dumps({
        "argv": [sys.executable, "-m", "ipykernel_launcher", "-f", "{connection_file}"],
        "display_name": "Carsharing analysis", "language": "python"}), encoding="utf-8")
    paths = [str(kernel_root)]
    # A --system-site-packages venv inherits Python modules but not their data
    # files. A normal isolated venv uses only its own installed templates.
    if not (Path(sys.prefix) / "share/jupyter/nbconvert/templates").exists():
        paths.append(str(Path(sys.base_prefix) / "share/jupyter"))
    if os.environ.get("JUPYTER_PATH"):
        paths.append(os.environ["JUPYTER_PATH"])
    os.environ["JUPYTER_PATH"] = os.pathsep.join(paths)
    print("Starting a fresh notebook kernel...", flush=True)
    path = ROOT / "notebooks/funnel_analysis.ipynb"
    notebook = nbformat.read(path, as_version=4)
    client = NotebookClient(notebook, timeout=180, startup_timeout=45, kernel_name="carsharing-analysis",
                            resources={"metadata": {"path": str(ROOT)}})
    client.execute()
    if any(output.output_type == "error" for cell in notebook.cells for output in cell.get("outputs", [])):
        raise RuntimeError("Notebook contains an error output")
    # Keep portable metadata: recipients can select their own standard kernel.
    notebook.metadata["kernelspec"] = {"display_name": "Python 3", "language": "python", "name": "python3"}
    nbformat.write(notebook, path)
    subprocess.run([sys.executable, str(ROOT / 'scripts/build_report.py')], check=True)
    executed = sum(cell.cell_type == "code" for cell in notebook.cells)
    print(f"Executed {executed} code cells in a fresh kernel; updated reports/analysis.pdf")


if __name__ == "__main__":
    main()
