"""Unit tests for the numpy plugin's ``register()`` wiring and generated definitions.

Runtime-free: ``register()`` is driven against a stub PluginManager that records the ``add_*``
calls; no fusil runtime stack is needed. Requires numpy (the plugin's hard dependency).
"""

import unittest
from types import SimpleNamespace

try:
    import numpy  # noqa: F401

    from fusil_numpy_plugin import register

    HAVE_NUMPY = True
except ImportError:  # pragma: no cover
    HAVE_NUMPY = False


class StubManager:
    def __init__(self):
        self.cli_options = []
        self.argument_generators = []  # (func, category, weight, condition)
        self.definitions_providers = []
        self.dependencies = []

    def add_cli_option(self, *args, **kwargs):
        self.cli_options.append((args, kwargs))

    def add_argument_generator(self, func, category, weight=1, condition=None):
        self.argument_generators.append((func, category, weight, condition))

    def add_definitions_provider(self, func):
        self.definitions_providers.append(func)

    def declare_dependency(self, name, required_version=None):
        self.dependencies.append(name)


def _registered():
    m = StubManager()
    register(m)
    return m


@unittest.skipUnless(HAVE_NUMPY, "numpy not importable")
class TestRegisterWiring(unittest.TestCase):
    def test_declares_numpy_and_no_numpy_option(self):
        m = _registered()
        self.assertEqual(m.dependencies, ["numpy"])
        self.assertIn("--no-numpy", [args[0] for args, _ in m.cli_options])

    def test_generators_in_both_pools_weight_50(self):
        m = _registered()
        by_cat = {cat: (w, cond) for _f, cat, w, cond in m.argument_generators}
        self.assertEqual(set(by_cat), {"simple", "complex"})
        self.assertEqual(by_cat["simple"][0], 50)
        self.assertEqual(by_cat["complex"][0], 50)

    def test_generator_returns_a_tricky_numpy_name(self):
        m = _registered()
        gen = m.argument_generators[0][0]
        (name,) = gen()
        self.assertTrue(name.startswith("numpy_"))


@unittest.skipUnless(HAVE_NUMPY, "numpy not importable")
class TestActivationCondition(unittest.TestCase):
    def _condition(self):
        return _registered().argument_generators[0][3]

    def test_active_by_default(self):
        self.assertTrue(self._condition()(SimpleNamespace(), "anything"))

    def test_no_numpy_disables(self):
        self.assertFalse(self._condition()(SimpleNamespace(no_numpy=True), "anything"))

    def test_no_external_references_disables_injection(self):
        cond = self._condition()
        self.assertFalse(cond(SimpleNamespace(external_references=False), "anything"))


@unittest.skipUnless(HAVE_NUMPY, "numpy not importable")
class TestDefinitionsProvider(unittest.TestCase):
    def test_none_when_no_numpy(self):
        provider = _registered().definitions_providers[0]
        self.assertIsNone(provider(SimpleNamespace(no_numpy=True), "json"))

    def test_emits_numpy_import_and_setup(self):
        provider = _registered().definitions_providers[0]
        code = provider(SimpleNamespace(), "json")
        self.assertIn("import numpy", code)
        self.assertIn("numpy_", code)  # references the pre-built objects
        # The emitted setup must compile as valid Python.
        compile(code, "<numpy-defs>", "exec")


if __name__ == "__main__":
    unittest.main()
