"""L12 docs lane: packaging and doc-consistency checks."""
import ast
import glob
import os
import re
import shutil
import subprocess
import sys

try:
    import tomllib                      # Python 3.11+
except ImportError:
    import tomli as tomllib             # installed with pytest below 3.11

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def _toml(rel):
    return tomllib.loads(_read(rel))


def _setup_py_modules():
    for node in ast.walk(ast.parse(_read("setup.py"))):
        if isinstance(node, ast.keyword) and node.arg == "py_modules":
            return ast.literal_eval(node.value)
    raise AssertionError("setup.py has no py_modules")


def _local_imports(rel):
    """Every repo-local module a file imports, at any depth (functions and try blocks too)."""
    local = {os.path.basename(p)[:-3] for p in glob.glob(os.path.join(ROOT, "*.py"))}
    local |= {"plaque_stats", "app", "precise"}
    found = set()
    for node in ast.walk(ast.parse(_read(rel))):
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            names = ([node.module + "." + a.name for a in node.names]
                     if node.module == "plaque_stats" else [node.module])
        else:
            continue
        for name in names:
            parts = name.split(".")
            if parts[0] not in local:
                continue
            found.add(".".join(parts[:2]) if parts[0] == "plaque_stats" else parts[0])
    return found


def test_d2_every_local_import_of_a_packaged_module_is_packaged():
    packaged = _toml("pyproject.toml")["tool"]["setuptools"]["py-modules"]
    missing = []
    for mod in packaged:
        for dep in _local_imports(mod.replace(".", "/") + ".py"):
            # `import legend_key` is plaque_turbidity's fallback for running inside plaque_stats/
            if dep != "legend_key" and dep not in packaged:
                missing.append("%s imports %s" % (mod, dep))
    assert missing == []
    assert sorted(_setup_py_modules()) == sorted(packaged)


def _copy_tree_for_build(tmp_path):
    src = tmp_path / "src"
    (src / "plaque_stats").mkdir(parents=True)
    for p in glob.glob(os.path.join(ROOT, "*.py")) + [os.path.join(ROOT, n) for n in
                                                     ("pyproject.toml", "README.md")]:
        shutil.copy(p, str(src))
    for p in glob.glob(os.path.join(ROOT, "plaque_stats", "*.py")):
        shutil.copy(p, str(src / "plaque_stats"))
    return src


def test_d2_built_modules_can_make_a_legend_key(tmp_path):
    """Build what setup.py lists into a temp folder and make a key using only that folder."""
    src = _copy_tree_for_build(tmp_path)
    lib = tmp_path / "lib"
    subprocess.check_call([sys.executable, "-B", "setup.py", "-q", "build_py", "--build-lib", str(lib)],
                          cwd=str(src))
    empty = tmp_path / "empty"
    empty.mkdir()
    code = ("import sys; sys.path.insert(0, sys.argv[1]); import plaque_turbidity as t\n"
            "lk = t._legend_key_module(); assert lk is not None, 'no legend_key'\n"
            "print(lk.__file__)\n"
            "print(lk.text_starter(lk.make_key([lk.entry('T4', '#000000', kind='line')])))\n")
    out = subprocess.check_output([sys.executable, "-I", "-B", "-c", code, str(lib)],
                                  cwd=str(empty), universal_newlines=True)
    assert str(lib) in out.splitlines()[0]
    assert "T4" in out


def test_d13_stats_package_lists_its_guide():
    files = _toml("plaque_stats/pyproject.toml")["tool"]["setuptools"]["data-files"]["share/plaque_stats"]
    assert "GUIDE.html" in files
    for name in files:
        assert os.path.isfile(os.path.join(ROOT, "plaque_stats", name))


def test_d1_documented_source_installs_include_scipy():
    assert re.search(r"(?m)^\s*- scipy>=", _read("environment.yml"))
    req = _read("requirements.txt")
    assert re.search(r"(?m)^scipy>=", req) and re.search(r"(?m)^PySide6", req)
    desktop = _toml("pyproject.toml")["project"]["optional-dependencies"]["desktop"]
    assert {d.split(">")[0] for d in desktop} == {"PySide6", "scipy"}
    assert "'desktop': [%s]" % ", ".join(repr(d) for d in desktop) in _read("setup.py")
