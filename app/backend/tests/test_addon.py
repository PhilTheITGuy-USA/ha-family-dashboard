"""The add-on files that Home Assistant reads."""

import re
from pathlib import Path

import family_app

APP_FOLDER = Path(__file__).resolve().parents[2]


def manifest() -> str:
    return (APP_FOLDER / "config.yaml").read_text(encoding="utf-8")


def test_version_matches_the_code():
    # The page shows the code's version, and Home Assistant offers updates by the manifest's.
    assert re.search(r'^version: "([^"]+)"', manifest(), re.M)[1] == family_app.__version__


def test_everyone_can_open_it_but_only_through_ingress():
    keys = dict(re.findall(r"^(\w+): *(\S*)", manifest(), re.M))
    assert keys["ingress"] == "true"
    assert keys["panel_admin"] == "false"
    assert not {"ports", "host_network", "homeassistant_api", "hassio_api"} & keys.keys()


def test_development_stand_in_is_not_copied_into_the_image():
    dockerfile = (APP_FOLDER / "Dockerfile").read_text(encoding="utf-8")
    copies = re.findall(r"^COPY (.+)$", dockerfile, re.M)
    assert copies
    assert not [c for c in copies if "dev/" in c or c.startswith((". ", "./ "))]


def test_google_client_can_be_configured():
    # The Supervisor writes these to options.json, where server.py reads them. "password" hides
    # the secret on the configuration page.
    assert re.search(r'^  google_client_id: "str\?"$', manifest(), re.M)
    assert re.search(r'^  google_client_secret: "password\?"$', manifest(), re.M)
