"""Patch the pinned p4a v2026.05.09 package-install stage.

The upstream installer sets PYTHONPATH to target site-packages before
starting pip. This can import a mixture of target and venv pip modules.
Keep the repair in the build tooling, not the application.
"""
from pathlib import Path
import sys

OLD = """    # Use our hostpython to create the virtualenv
    host_python = sh.Command(ctx.hostpython)
    with current_directory(join(ctx.build_dir)):
        shprint(host_python, '-m', 'venv', 'venv')

        # Prepare base environment and upgrade pip:
        base_env = dict(copy.copy(os.environ))
        base_env["PYTHONPATH"] = ctx.get_site_packages_dir(arch)
        info('Upgrade pip to latest version')
        shprint(sh.bash, '-c', (
            "source venv/bin/activate && pip install -U pip"
        ), _env=copy.copy(base_env))

        # Install Cython in case modules need it to build:
        info('Install Cython in case one of the modules needs it to build')
        shprint(sh.bash, '-c', (
            "venv/bin/pip install Cython"
        ), _env=copy.copy(base_env))
"""
NEW = """    # AmpSuite build isolation repair for p4a v2026.05.09.
    # Host pip must not import modules from Android target site-packages.
    host_python = sh.Command(ctx.hostpython)
    with current_directory(join(ctx.build_dir)):
        venv_env = dict(copy.copy(os.environ))
        venv_env.pop("PYTHONPATH", None)
        venv_env.pop("PYTHONHOME", None)
        venv_env["PYTHONNOUSERSITE"] = "1"
        shprint(host_python, '-m', 'venv', '--clear', 'venv',
                _env=copy.copy(venv_env))

        info('Install pinned host pip in isolated build environment')
        shprint(sh.bash, '-c', (
            "venv/bin/python -m pip install --upgrade pip==25.3 && "
            "venv/bin/python -m pip --version"
        ), _env=copy.copy(venv_env))

        info('Install compatible host Cython in isolated build environment')
        shprint(sh.bash, '-c', (
            "venv/bin/python -m pip install Cython==3.0.12"
        ), _env=copy.copy(venv_env))

        # The later target dependency installation still receives the target
        # packages, with the isolated virtualenv prepended by upstream code.
        base_env = dict(copy.copy(os.environ))
        base_env["PYTHONPATH"] = ctx.get_site_packages_dir(arch)
"""

def patch(path: Path) -> bool:
    original = path.read_text(encoding="utf-8")
    if NEW in original and OLD not in original:
        return False
    if original.count(OLD) != 1:
        raise RuntimeError("Expected exactly one matching installer block; check pinned p4a version")
    changed = original.replace(OLD, NEW, 1)
    compile(changed, str(path), "exec")
    path.write_text(changed, encoding="utf-8")
    return True

if __name__ == "__main__":
    build_py = Path(sys.argv[1]) / "pythonforandroid" / "build.py"
    print("p4a installer isolation:", "patched" if patch(build_py) else "already patched")
