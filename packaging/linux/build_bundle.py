"""Assemble the Ubuntu release bundle from the exact current wheel."""
import argparse
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
import runpy
import tarfile
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]


def build(wheel, output):
    match = re.fullmatch(r"printowl-(\d+\.\d+\.\d+)-py3-none-any\.whl", wheel.name)
    if not match:
        raise ValueError("Unexpected printowl wheel name")
    version = match.group(1)
    payload = wheel.read_bytes()
    sources = set(runpy.run_path(str(ROOT / "packaging/export_source.py"))["PUBLIC_FILES"])
    with ZipFile(BytesIO(payload)) as archive:
        if archive.testzip() or len(set(archive.namelist())) != len(archive.namelist()):
            raise ValueError("Invalid wheel")
        for name in ("guardian/ubuntu.py", "guardian/__main__.py", "guardian/server.py",
                     "guardian/remote_read.py", "guardian/__init__.py"):
            if archive.read(name) != (ROOT / name).read_bytes():
                raise ValueError("Stale wheel")
        if f'__version__ = "{version}"'.encode() not in archive.read("guardian/__init__.py"):
            raise ValueError("Version mismatch")
        for name in archive.namelist():
            if (name.startswith("/") or ".." in name.split("/") or "\\" in name or
                    not (name.startswith(("guardian/", f"printowl-{version}.dist-info/"))
                         or name == "print_guardian.py")):
                raise ValueError("Unexpected wheel member")
            if name.startswith("guardian/") or name == "print_guardian.py":
                if name not in sources or (ROOT / name).read_bytes() != archive.read(name):
                    raise ValueError("Non-public or stale package member")
            elif name.split("/", 1)[1] not in {"METADATA", "WHEEL", "entry_points.txt", "top_level.txt",
                                               "RECORD", "licenses/LICENSE", "licenses/NOTICE.txt"}:
                raise ValueError("Unexpected wheel metadata")
    guide = (ROOT / "docs/UBUNTU.md").read_text(encoding="utf-8")
    guide = guide.replace("## 소스에서 설치", "## 로컬 패키지에서 설치")
    guide = guide.replace("[집 서버와 클라이언트의 역할](ALWAYS_ON.md)을 먼저 확인하세요. ", "")
    guide = guide.replace("저장소를 내려받은 뒤 `printowl` 폴더에서 실행하세요.", "압축 해제한 폴더에서 실행하세요.")
    guide = guide.replace("소스의 `printowl` 폴더", "압축 해제한 폴더")
    guide = guide.replace("pip install --no-deps .", f"pip install --no-index --no-deps ./{wheel.name}")
    if wheel.name not in guide:
        raise ValueError("Missing offline installation command")
    files = {wheel.name: payload, "docs/UBUNTU.md": guide.encode()}
    for name in ("LICENSE", "NOTICE.txt", "packaging/linux/printowl.service"):
        files[name] = (ROOT / name).read_bytes()
    files["SHA256SUMS"] = "".join(f"{sha256(data).hexdigest()}  {name}\n"
                                   for name, data in sorted(files.items())).encode()
    prefix = f"printowl-{version}-ubuntu"
    output.mkdir(parents=True, exist_ok=True)
    target = output / (prefix + ".tar.gz")
    with tarfile.open(target, "w:gz") as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(prefix + "/" + name)
            info.size = len(data)
            tar.addfile(info, BytesIO(data))
    target.with_suffix(".gz.sha256").write_text(f"{sha256(target.read_bytes()).hexdigest()}  {target.name}\n")
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(build(args.wheel, args.output))
