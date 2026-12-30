"""Las pruebas nunca deben leer el .env real, se ejecuten como se ejecuten."""

import os

os.environ["PYTHON_DOTENV_DISABLED"] = "1"
