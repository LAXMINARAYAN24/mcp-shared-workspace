"""Trusted child process. Only the guest CPython interpreter sees project code."""
import os
import sys
import threading

CHECK = """
from pathlib import Path
files = sorted(Path('/project').rglob('*.py'))
for path in files:
    compile(path.read_bytes(), str(path), 'exec')
print('Compiled', len(files), 'source files')
"""

TESTS = """
import sys, unittest
suite = unittest.defaultTestLoader.discover('/project/tests')
if not suite.countTestCases():
    sys.exit('No tests discovered')
result = unittest.TextTestRunner(verbosity=2).run(suite)
sys.exit(0 if result.wasSuccessful() else 1)
"""


def watch_parent() -> None:
    # The parent owns the only writer. A server crash closes it, including during sleep.
    if not os.read(0, 1):
        os._exit(125)


def main() -> int:
    import wasmtime

    threading.Thread(target=watch_parent, daemon=True).start()
    settings = wasmtime.Config()
    settings.consume_fuel = True
    settings.cranelift_opt_level = "none"
    engine = wasmtime.Engine(settings)
    module = wasmtime.Module.from_file(engine, "python.wasm")
    store = wasmtime.Store(engine)
    store.set_limits(memory_size=128 * 1024**2, table_elements=100_000, instances=1,
                     tables=2, memories=1)
    store.set_fuel(50_000_000_000)
    mode, name = sys.argv[1:]
    arguments = {
        "version": ["--version"],
        "check": ["-c", CHECK],
        "build": ["-c", CHECK],
        "test": ["-c", TESTS],
        "command": ["/project/commands/" + name + ".py"],
        "app": ["/project/app.py"],
    }
    wasi = wasmtime.WasiConfig()
    wasi.argv = ["/python.wasm", "-B", "-S", "-u", *arguments[mode]]
    env = [("PYTHONHOME", "/")]
    if mode in {"app", "test", "command"}:
        env.append(("PYTHONPATH", "/project"))
    wasi.env = env
    # No host stdin, environment, inherited sockets, writable directories or host imports.
    wasi.preopen_dir("lib", "/lib", fs_mutable=False)
    wasi.preopen_dir("project", "/project", fs_mutable=False)
    wasi.inherit_stdout()
    wasi.inherit_stderr()
    store.set_wasi(wasi)
    linker = wasmtime.Linker(engine)
    linker.define_wasi()
    instance = linker.instantiate(store, module)
    try:
        instance.exports(store)["_start"](store)
    except wasmtime.ExitTrap as exc:
        return exc.code if 0 <= exc.code <= 255 else 1
    except wasmtime.Trap as exc:
        print("WASI trap:", exc.trap_code, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as err:
        print("WASI worker error:", type(err).__name__, file=sys.stderr)
        sys.exit(1)
