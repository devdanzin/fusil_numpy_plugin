"""
Fusil numpy plugin.

Feeds fusil's Python fuzzer a large catalog of "tricky" numpy arrays/scalars as hostile
arguments, and embeds their setup code into every generated script. Unlike the h5py/cereggii
plugins (which activate only when their library is the target), numpy arrays are useful
hostile inputs for *any* C extension, so this plugin is active for every run whenever numpy
is importable -- reproducing the in-core behaviour it replaces (``--no-numpy`` still turns it
off; ``--no-external-references`` still suppresses the injected references).

This machinery used to live in-tree (``fusil/python/samples/tricky_numpy.py`` plus the numpy
branches of ``argument_generator``/``write_python_code``/``tricky_weird``). It was extracted so
the core generator carries no numpy-specific code.

Registers:
  * ``--no-numpy`` CLI option (opt-out, preserved from the core),
  * a ``simple``/``complex`` argument generator (weight 50 each) that references a random
    pre-built ``numpy_*`` object, and
  * a definitions provider that emits ``import numpy`` + the tricky-object setup source.
"""

import pathlib
import sys
from random import choice

try:
    import numpy  # noqa: F401

    from . import tricky_numpy

    _NUMPY_AVAILABLE = True
except ImportError as _e:  # pragma: no cover - depends on the optional numpy dep
    _NUMPY_AVAILABLE = False
    _IMPORT_ERROR = _e

if _NUMPY_AVAILABLE:
    # Names of the pre-built tricky objects (top-level ``numpy_*`` in the sample module) and
    # the module's own source (embedded verbatim into generated scripts to build them).
    _TRICKY_NUMPY_NAMES = [name for name in dir(tricky_numpy) if name.startswith("numpy_")]
    _TRICKY_NUMPY_SOURCE = pathlib.Path(tricky_numpy.__file__).read_text()


def _numpy_active(config, module_name=None) -> bool:
    """Active for every target unless the user opted out via --no-numpy, and (for injected
    references) --no-external-references."""
    return not getattr(config, "no_numpy", False) and getattr(config, "external_references", True)


def register(manager):
    """Plugin entry point (``fusil.plugins`` group)."""
    if not _NUMPY_AVAILABLE:
        print(
            f"[numpy plugin] numpy unavailable ({_IMPORT_ERROR}); numpy fuzzing disabled.",
            file=sys.stderr,
        )
        return

    manager.declare_dependency("numpy")

    # Preserve the core's opt-out flag.
    manager.add_cli_option(
        "--no-numpy",
        action="store_true",
        default=False,
        help="Don't inject tricky numpy arrays as fuzzing arguments (default: use numpy).",
    )

    # --- Argument generator: reference a random pre-built tricky numpy object. ---
    def gen_tricky_numpy():
        return [choice(_TRICKY_NUMPY_NAMES)]

    # weight 50 in both pools, matching the historical in-core injection.
    manager.add_argument_generator(gen_tricky_numpy, "simple", weight=50, condition=_numpy_active)
    manager.add_argument_generator(gen_tricky_numpy, "complex", weight=50, condition=_numpy_active)

    # --- Definitions: import numpy + build the tricky-object catalog in the child. ---
    def provide_numpy_definitions(config, module_name):
        # Emitted whenever numpy is not opted out (the objects are defined even if
        # --no-external-references suppresses their use as arguments), matching the core.
        if getattr(config, "no_numpy", False):
            return None
        return "\n".join(
            [
                "# --- BEGIN numpy plugin definitions ---",
                "import numpy",
                _TRICKY_NUMPY_SOURCE,
                "# --- END numpy plugin definitions ---",
            ]
        )

    manager.add_definitions_provider(provide_numpy_definitions)
