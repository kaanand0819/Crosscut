"""Package reviewed source and Netlify assets without local footage or secrets."""
from pathlib import Path
import zipfile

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
        if path.is_file():archive.write(path,path.relative_to(root/'site'))
print(f'Source package: {source.stat().st_size:,} bytes')
print(f'Netlify package: {publication.stat().st_size:,} bytes')
