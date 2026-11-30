"""Transferencia de evidencia y modelos locales, sin copiar entornos virtuales."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import stat
import subprocess
import uuid
from datetime import datetime, timezone
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

REPOSITORY = "https://github.com/bdpvega01-cell/deepteam-grupo2.git"
MANIFEST = "CONTINUACION.json"
MAX_BYTES = 32 * 1024 ** 3


def digest_file(path):
    result = hashlib.sha256()
    with Path(path).open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def list_runs(root):
    runs = []
    for folder in sorted((Path(root) / "reportes").glob("*")):
        if not folder.is_dir():
            continue
        metadata, stages = {}, []
        try:
            if (folder / "run.json").exists():
                metadata = json.loads((folder / "run.json").read_text(encoding="utf-8-sig"))
            if (folder / "stages.json").exists():
                stages = json.loads((folder / "stages.json").read_text(encoding="utf-8-sig"))
        except (ValueError, OSError):
            continue
        if not isinstance(metadata, dict) or not isinstance(stages, list):
            continue
        runs.append({"id": folder.name, "profile": metadata.get("profile"),
                     "model": metadata.get("model"), "resumable": bool(metadata.get("engines")),
                     "stages": stages})
    return runs


def _allowed_path(name):
    if "\\" in name:
        raise ValueError(f"Ruta ZIP no permitida: {name}")
    path = PurePosixPath(name)
    parts = path.parts
    reserved = {"CON", "PRN", "AUX", "NUL", *[f"COM{i}" for i in range(1, 10)],
                *[f"LPT{i}" for i in range(1, 10)]}
    if (path.is_absolute() or not parts or any(
            p in (".", "..") or ":" in p or p.endswith((" ", ".")) or
            p.split(".")[0].upper() in reserved for p in parts)):
        raise ValueError(f"Ruta ZIP no permitida: {name}")
    allowed = (len(parts) > 1 and parts[0] == "reportes" or
               len(parts) > 2 and parts[:2] == (".tools", "models") or
               len(parts) > 2 and parts[:2] == (".runtime", "origen"))
    if not allowed:
        raise ValueError(f"El archivo intenta modificar código o configuración: {name}")
    return path


def export_state(root, destination, include_models=False):
    root = Path(root).resolve()
    destination = Path(destination).resolve()
    if destination.exists():
        raise ValueError("El ZIP de destino ya existe; usa un nombre nuevo para conservarlo.")
    sources = [(root / "reportes", "reportes")]
    if include_models:
        sources.append((root / ".tools/models", ".tools/models"))
    files = []
    for directory, prefix in sources:
        if destination.is_relative_to(directory):
            raise ValueError("Guarda el ZIP fuera de los directorios que estás exportando.")
        if not directory.exists():
            continue
        for source in sorted(directory.rglob("*")):
            if source.is_file() and not source.is_symlink() and source.resolve().is_relative_to(directory.resolve()):
                name = PurePosixPath(prefix, *source.relative_to(directory).parts).as_posix()
                _allowed_path(name)
                files.append((source, name))
    for name in ("hardware.json", "environment.json", "test-results.txt", "dependency-checks.txt", "tencent-source-commit.txt"):
        source = root / ".runtime" / name
        if source.is_file():
            files.append((source, f".runtime/origen/{name}"))
    if sum(source.stat().st_size for source, _ in files) > MAX_BYTES:
        raise ValueError("La transferencia supera 32 GB; exporta menos modelos.")
    commit, dirty = None, None
    try:
        result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True)
        if result.returncode == 0:
            commit = result.stdout.strip()
            result = subprocess.run(["git", "status", "--porcelain"], cwd=root, capture_output=True, text=True)
            dirty = bool(result.stdout.strip())
    except OSError:
        pass
    metadata = {"schema_version": 1, "created_at": datetime.now(timezone.utc).isoformat(),
                "repository": REPOSITORY, "git_commit": commit, "working_tree_dirty": dirty,
                "includes_models": include_models, "runs": list_runs(root), "files": []}
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".part-" + uuid.uuid4().hex)
    try:
        with ZipFile(temporary, "w", compression=ZIP_DEFLATED, allowZip64=True) as archive:
            for source, name in files:
                before = source.stat()
                sha256 = digest_file(source)
                archive.write(source, name, compress_type=ZIP_STORED if name.startswith(".tools/models/") else ZIP_DEFLATED)
                after = source.stat()
                if before.st_size != after.st_size or before.st_mtime_ns != after.st_mtime_ns:
                    raise ValueError(f"El archivo cambió durante la exportación: {name}. Detén los escaneos y repite.")
                metadata["files"].append({"path": name, "size": after.st_size, "sha256": sha256})
            archive.writestr(MANIFEST, json.dumps(metadata, ensure_ascii=False, indent=2))
        temporary.replace(destination)
    finally:
        if temporary.exists():
            temporary.unlink()
    return metadata


def import_state(root, archive_path):
    root = Path(root).resolve()
    archive_path = Path(archive_path).resolve()
    root.mkdir(parents=True, exist_ok=True)
    with ZipFile(archive_path) as archive:
        info = archive.getinfo(MANIFEST)
        if info.file_size > 8 * 1024 * 1024:
            raise ValueError("El manifiesto de transferencia es demasiado grande.")
        manifest = json.loads(archive.read(MANIFEST))
        if manifest.get("schema_version") != 1 or not isinstance(manifest.get("files"), list):
            raise ValueError("Formato de transferencia no compatible.")
        entries = manifest["files"]
        if sum(entry["size"] for entry in entries) > MAX_BYTES:
            raise ValueError("La transferencia supera 32 GB.")
        names = [entry["path"] for entry in entries]
        if len({name.casefold() for name in names}) != len(names):
            raise ValueError("La transferencia contiene rutas duplicadas.")
        expected = set(names) | {MANIFEST}
        if len(archive.namelist()) != len(expected) or set(archive.namelist()) != expected:
            raise ValueError("El contenido del ZIP no coincide con su manifiesto.")
        destinations = []
        # Validate every path, checksum and collision before modifying any report.
        for entry in entries:
            relative = _allowed_path(entry["path"])
            target = root.joinpath(*relative.parts)
            if not target.resolve().is_relative_to(root):
                raise ValueError(f"La ruta sale del proyecto: {entry['path']}")
            member = archive.getinfo(entry["path"])
            if stat.S_ISLNK(member.external_attr >> 16) or member.file_size != entry["size"]:
                raise ValueError(f"Entrada ZIP no válida: {entry['path']}")
            digest = hashlib.sha256()
            with archive.open(member) as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
            if digest.hexdigest() != entry["sha256"]:
                raise ValueError(f"Checksum incorrecto: {entry['path']}")
            if target.exists() and (not target.is_file() or digest_file(target) != entry["sha256"]):
                raise ValueError(f"Ya existe otra versión de {entry['path']}. Importa en un clon nuevo para conservar ambas.")
            destinations.append((entry, target))
        needed = sum(entry["size"] for entry, target in destinations if not target.exists())
        if needed > shutil.disk_usage(root).free:
            raise ValueError("No hay espacio libre suficiente para importar el estado.")
        for entry, target in destinations:
            if target.exists():
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            temporary = target.with_name(target.name + ".part-" + uuid.uuid4().hex)
            try:
                with archive.open(entry["path"]) as source, temporary.open("xb") as output:
                    shutil.copyfileobj(source, output, length=1024 * 1024)
                temporary.replace(target)
            finally:
                if temporary.exists():
                    temporary.unlink()
    record = root / ".runtime" / "ultima-importacion.json"
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text(json.dumps({"created_at": manifest["created_at"], "source_commit": manifest.get("git_commit"),
                                  "includes_models": manifest["includes_models"], "files": len(entries)}, indent=2), encoding="utf-8")
    return manifest
