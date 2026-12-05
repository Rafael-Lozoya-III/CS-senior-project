from copy import deepcopy

from .settings import *

# Isolate automated tests from the demonstration database.
DATABASES = deepcopy(DATABASES)

DATABASES["default"]["NAME"] = "team_match_regression"
DATABASES["default"]["TEST"] = {
    "NAME": "test_team_match_regression",
    "MIRROR": None,
}