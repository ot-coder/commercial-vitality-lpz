"""Leipzig's annual firm statistics."""

from urllib.request import urlopen

URL = ("https://statistik.leipzig.de/opendata/api/kdvalues"
       "?kategorie_nr=8&rubrik_nr=1&periode=y&format=json")
CREDIT = "Stadt Leipzig, Leipzig-Informationssystem / IHK zu Leipzig, dl-de/by-2-0"
TOTAL = "Firmen insgesamt"


def download() -> bytes:
    with urlopen(URL, timeout=60) as response:
        if response.status != 200:
            raise ValueError(f"Unexpected Leipzig response: HTTP {response.status}")
        return response.read()
