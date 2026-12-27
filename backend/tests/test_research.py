import httpx

from app.integrations import images, research
from app.integrations.research import merge_sources, normalize_doi, normalize_url


def test_arxiv_addresses_become_one():
    variants = ["http://arxiv.org/html/2510.16850v1", "https://arxiv.org/html/2510.16850v1/", "https://arxiv.org/pdf/2510.16850v1.pdf", "http://arxiv.org/abs/2510.16850v1"]
    assert {normalize_url(url) for url in variants} == {"https://arxiv.org/abs/2510.16850"}


def test_duplicates_merge_by_doi_or_address_and_keep_their_id():
    first, number = merge_sources([], [{"title": "Paper", "doi": "https://doi.org/10.1234/ABC", "url": "https://doi.org/10.1234/ABC"}, {"title": "Page", "url": "http://example.org/a/?utm_source=x"}], "sec-1", 1)
    second, number = merge_sources(first, [{"title": "Same paper", "url": "https://doi.org/10.1234/abc"}, {"title": "Same page", "url": "https://example.org/a"}, {"title": "New", "url": "https://example.org/b"}], "sec-2", number)
    assert [item["id"] for item in second] == ["S1", "S2", "S3"] and number == 4
    assert second[0]["section_ids"] == ["sec-1", "sec-2"] and second[2]["section_ids"] == ["sec-2"]
    assert normalize_doi("https://doi.org/10.1234/ABC.") == "10.1234/abc"


async def test_one_failed_search_leaves_a_note_and_keeps_the_other(monkeypatch):
    async def works(_query): return [{"title": "Found", "url": "https://example.org"}]
    async def fails(_query): raise httpx.ConnectError("down")
    monkeypatch.setattr(research.settings, "tavily_api_key", "key")
    monkeypatch.setattr(research, "search_openalex", works)
    monkeypatch.setattr(research, "search_tavily", fails)
    found, notes = await research.find_sources("light")
    assert len(found) == 1 and "Web search did not answer" in notes[0]


async def test_academic_and_official_sources_come_first(monkeypatch):
    async def works(_query): return [{"title": f"Paper {number}", "container": "Journal"} for number in range(5)]
    async def web(_query): return [{"title": "Blog", "container": "someblog.com"}, {"title": "Health agency", "container": "cdc.gov"}]
    monkeypatch.setattr(research.settings, "tavily_api_key", "key")
    monkeypatch.setattr(research, "search_openalex", works)
    monkeypatch.setattr(research, "search_tavily", web)
    found, _ = await research.find_sources("vaccines")
    assert [item["title"] for item in found] == ["Paper 0", "Paper 1", "Paper 2", "Paper 3", "Health agency", "Blog"]


def test_adverts_never_become_captions():
    photo = {"description": "Follow me on instagram @someone, paypal.me/x", "alt_description": "white and blue syringe"}
    assert images._caption(photo, "vaccine") == "White and blue syringe" and images._caption({"description": photo["description"]}, "vaccine") == "Vaccine"


async def test_commons_keeps_only_open_licences_with_credit(monkeypatch):
    def page(index, licence): return {"index": index, "title": f"File:Map {index}.jpg", "imageinfo": [{"url": f"https://upload.example/{index}.jpg", "mime": "image/jpeg", "width": 900, "descriptionurl": "https://commons.example", "extmetadata": {"LicenseShortName": {"value": licence}, "Artist": {"value": "<b>A. Mapper</b>"}}}]}
    transport = httpx.MockTransport(lambda _request: httpx.Response(200, json={"query": {"pages": {"1": page(1, "Fair use"), "2": page(2, "CC BY-SA 4.0")}}}))
    original = httpx.AsyncClient
    monkeypatch.setattr(images.httpx, "AsyncClient", lambda **kwargs: original(transport=transport, **kwargs))
    found = await images.search_commons("map")
    assert found["url"].endswith("2.jpg") and found["credit"] == "A. Mapper, Wikimedia Commons, CC BY-SA 4.0"
