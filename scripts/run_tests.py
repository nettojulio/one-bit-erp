"""Executa a suíte completa e falha também se houver testes pulados."""

from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))


def main():
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"),top_level_dir=str(ROOT))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if result.skipped:
        print("A verificação completa exige banco local restrito configurado: testes pulados não aprovam o CI.",file=sys.stderr)
    return 0 if result.wasSuccessful() and result.testsRun and not result.skipped else 1


if __name__ == "__main__":
    sys.exit(main())
