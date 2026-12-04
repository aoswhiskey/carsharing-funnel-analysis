"""Execute notebook in a fresh kernel and export a self-contained static HTML."""

import json
import os
from pathlib import Path
import re
import sys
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
from nbconvert import HTMLExporter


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
    exporter = HTMLExporter(template_name="classic", exclude_input=True,
                            exclude_input_prompt=True, exclude_output_prompt=True)
    body, _ = exporter.from_notebook_node(notebook, resources={"metadata": {
        "name": "Воронка каршеринга — анализ и план проверки"}})
    # All figures/tables are already static and embedded. Optional CDN scripts
    # from the notebook template are unnecessary for this offline report.
    body = re.sub(r"<script\b[^>]*>[\s\S]*?</script>", "", body, flags=re.IGNORECASE)
    body = re.sub(r'<link\b[^>]*href=[\"\']https?://[^>]*>', "", body, flags=re.IGNORECASE)
    style = """<style>
    body{background:#f5f7f9;color:#243746;font-family:Arial,sans-serif;line-height:1.55}
    #notebook-container{max-width:1180px;margin:24px auto;padding:34px;background:white;box-shadow:none}
    h1{font-size:30px!important;line-height:1.3!important} h2{color:#245b78;margin-top:30px!important}
    .text_cell_render{font-size:15px} table{font-size:12px!important} img{max-width:100%;height:auto}
    @media print{body{background:white}#notebook-container{margin:0;padding:0}}
    </style>"""
    body = body.replace("</head>", style + "\n</head>")
    report = ROOT / "reports/analysis.html"
    report.parent.mkdir(exist_ok=True)
    report.write_text(body, encoding="utf-8")
    executed = sum(cell.cell_type == "code" for cell in notebook.cells)
    print(f"Executed {executed} code cells in a fresh kernel; exported reports/analysis.html")


if __name__ == "__main__":
    main()
