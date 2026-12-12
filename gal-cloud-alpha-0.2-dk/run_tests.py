from pathlib import Path
import sys
import unittest


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.discover(str(Path(__file__).resolve().parent / "tests"))
    sys.exit(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())
