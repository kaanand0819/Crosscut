"""Package reviewed source and Netlify assets without local footage or secrets."""
from pathlib import Path
import zipfile
import sys

private_source = "--private-source" in sys.argv

root=Path(__file__).resolve().parent.parent
source=root/'site/downloads/crosscut-source.zip'
allowed=[]
for folder in ('app','tests','scripts','site'):
    for path in (root/folder).rglob('*'):
        relative=path.relative_to(root)
        if not path.is_file() or '__pycache__' in relative.parts or 'downloads' in relative.parts:
            continue
        if path.suffix in {'.pyc','.pyo'}:
            continue
        allowed.append(path)
for filename in ('README.md','pyproject.toml','requirements-lock.txt','config.yaml','Dockerfile','compose.yaml','launch.command','.gitignore','.dockerignore','netlify.toml','eval/compare.py','eval/smoke_detector.py','videos/.gitkeep'):
    path=root/filename
    if path.is_file():allowed.append(path)
source.parent.mkdir(parents=True,exist_ok=True)
with zipfile.ZipFile(source,'w',zipfile.ZIP_DEFLATED) as archive:
    for path in sorted(allowed):archive.write(path,Path('Crosscut')/path.relative_to(root))
publication=root/'crosscut-netlify.zip'
with zipfile.ZipFile(publication,'w',zipfile.ZIP_DEFLATED) as archive:
    for path in (root/'site').rglob('*'):
        if not path.is_file() or 'downloads' in path.relative_to(root/'site').parts:
            continue
        if private_source and path.name=='index.html':
            html=path.read_text()
            html=html.replace('<a class="button primary" href="https://github.com/kaanand0819/Crosscut/archive/refs/heads/main.zip">Download the local app ↓</a>','<a class="button primary" href="#demo">Watch the demo ↓</a>')
            html=html.replace('<a class="button" href="#demo">Watch the demo</a>','<a class="button" href="https://kaanand-portfolio.netlify.app/#projects">More projects ↗</a>')
            html=html.replace('Source download · Python 3.11–3.13 · FFmpeg for playback','Public walkthrough · Full local app source is in a private GitHub repository')
            html=html.replace('<a class="button" href="https://github.com/kaanand0819/Crosscut" target="_blank" rel="noopener noreferrer">View source on GitHub ↗</a><a class="button" href="https://github.com/kaanand0819/Crosscut/archive/refs/heads/main.zip">Download ZIP ↓</a>','<a class="button" href="https://kaanand-portfolio.netlify.app/#contact">Get in touch ↗</a>')
            html=html.replace('Demo + source link','Public walkthrough')
            html=html.replace('and download the Python app.','and explore its workflow.')
            html=html.replace('shows the workflow and provides the app.','shows the workflow. The full source is currently private.')
            html=html.replace('Download and unzip the app. Install Python 3.11–3.13 and FFmpeg, then double-click <code>launch.command</code> on macOS. The launcher installs the Python dependencies and opens the local workspace.','The full app runs locally with Python 3.11–3.13 and FFmpeg. Its launcher installs dependencies and opens a video workspace on the user’s machine. The source repository is currently private.')
            archive.writestr('index.html',html)
        else:
            archive.write(path,path.relative_to(root/'site'))
print(f'Source package: {source.stat().st_size:,} bytes')
print(f'Netlify package: {publication.stat().st_size:,} bytes')
