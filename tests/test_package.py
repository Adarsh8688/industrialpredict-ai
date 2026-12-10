from importlib.metadata import version

import industrialpredict_ai


def test_package_installs_and_imports():
    assert industrialpredict_ai.__name__ == "industrialpredict_ai"
    assert version("industrialpredict-ai")
