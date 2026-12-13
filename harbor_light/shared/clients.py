"""Thin API clients for Virtuous, LedgerOne and MailPoint.

These are shared by every integration we host for a customer.
"""
import time
import requests

from shared.config import load_config
from shared.log import get_logger

log = get_logger("clients")


def _fmt(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _retry_delay(response, attempt):
    retry_after = response.headers.get("Retry-After")
    if retry_after:
        try:
            return max(float(retry_after), 2 ** attempt)
        except (TypeError, ValueError):
            pass
    return 2 ** attempt


class VirtuousClient:
    PAGE_SIZE = 50

    def __init__(self, cfg=None):
        cfg = (cfg or load_config())["virtuous"]
        self.base = cfg["base_url"]
        self.session = requests.Session()
        self.session.headers["Authorization"] = f"Bearer {cfg['api_key']}"

    def _get(self, path, params=None, max_retries=5):
        resp = None
        for attempt in range(max_retries):
            resp = self.session.get(self.base + path, params=params, timeout=30)
            if resp.status_code == 429:
                wait = _retry_delay(resp, attempt)
                log.warning("Rate limited (429) on %s; retrying in %ss", path, wait)
                time.sleep(wait)
                continue
            if resp.status_code >= 500:
                wait = 2 ** attempt
                log.warning("Server error (%s) on %s; retrying in %ss", resp.status_code, path, wait)
                time.sleep(wait)
                continue
            return resp
        return resp

    def _post(self, path, body, max_retries=5):
        resp = None
        for attempt in range(max_retries):
            resp = self.session.post(self.base + path, json=body, timeout=30)
            if resp.status_code == 429:
                wait = _retry_delay(resp, attempt)
                log.warning("Rate limited (429) on POST %s; retrying in %ss", path, wait)
                time.sleep(wait)
                continue
            if resp.status_code >= 500:
                wait = 2 ** attempt
                log.warning("Server error (%s) on POST %s; retrying in %ss", resp.status_code, path, wait)
                time.sleep(wait)
                continue
            return resp
        return resp

    # --- gifts / projects (used by gl_posting)
    def get_projects(self):
        r = self._get("/api/projects")
        r.raise_for_status()
        return r.json()

    def query_gifts(self, modified_since, modified_before, max_retries=5):
        """Yield every gift modified in [modified_since, modified_before)."""
        skip = 0
        total = None
        fetched = 0

        while True:
            params = {
                "modifiedSince": _fmt(modified_since),
                "modifiedBefore": _fmt(modified_before),
                "skip": skip,
                "take": self.PAGE_SIZE,
            }
            resp = None
            for attempt in range(max_retries):
                resp = self._get("/api/gifts", params)
                if resp.status_code == 429:
                    retry_after = int(resp.headers.get("Retry-After", 1))
                    wait = max(retry_after, 2 ** attempt)
                    log.warning("Rate limited (429) on /api/gifts skip=%s; retrying in %ss", skip, wait)
                    time.sleep(wait)
                    continue
                if resp.status_code >= 500:
                    wait = 2 ** attempt
                    log.warning("Server error (%s) on /api/gifts skip=%s; retrying in %ss", resp.status_code, skip, wait)
                    time.sleep(wait)
                    continue
                break

            if resp is None or resp.status_code != 200:
                status = resp.status_code if resp is not None else "no response"
                raise RuntimeError(f"Failed to fetch gifts at skip={skip}: HTTP {status}")

            body = resp.json()
            if total is None and "total" in body:
                total = body["total"]

            page = body["list"]
            if not page:
                break

            yield from page
            fetched += len(page)
            skip += len(page)

            if total is not None and fetched >= total:
                break

        if total is not None and fetched < total:
            raise RuntimeError(f"Incomplete gift retrieval: fetched {fetched} of {total}")

    # --- contacts (useful for caging_intake)
    def list_contacts(self, skip=0, take=100):
        r = self._get("/api/contacts", {"skip": skip, "take": take})
        r.raise_for_status()
        return r.json()
    def iter_all_contacts(self):
        skip = 0
        while True:
            body = self.list_contacts(skip=skip, take=100)
            page = body["list"]
            if not page:
                break
            yield from page
            skip += len(page)
            if skip >= body.get("total", 0):
                break


    def search_contacts(self, q):
        r = self._get("/api/contacts/search", {"q": q})
        r.raise_for_status()
        return r.json()["list"]

    def get_contact(self, contact_id):
        r = self._get(f"/api/contacts/{contact_id}")
        r.raise_for_status()
        return r.json()

    # --- import batches (useful for caging_intake)
    def create_import_batch(self, name, source):
        r = self._post("/api/import-batches", {"name": name, "source": source})
        r.raise_for_status()
        return r.json()

    def add_import_gift(self, batch_id, gift):
        r = self._post(f"/api/import-batches/{batch_id}/gifts", gift)
        r.raise_for_status()
        return r.json()

    def list_import_batches(self):
        r = self._get("/api/import-batches")
        r.raise_for_status()
        return r.json()

    def list_import_gifts(self, batch_id):
        r = self._get(f"/api/import-batches/{batch_id}/gifts")
        r.raise_for_status()
        return r.json()


class LedgerOneClient:
    def __init__(self, cfg=None):
        cfg = (cfg or load_config())["ledgerone"]
        self.base = cfg["base_url"]
        self.session = requests.Session()
        self.session.headers["X-Api-Key"] = cfg["api_key"]

    def get_accounts(self):
        r = self.session.get(self.base + "/v1/accounts", timeout=30)
        r.raise_for_status()
        return r.json()

    def post_journal_entry(self, entry):
        r = self.session.post(self.base + "/v1/journal-entries", json=entry, timeout=30)
        if r.status_code == 409:
            body = r.json()
            body["duplicate"] = True
            return body
        r.raise_for_status()
        return r.json()

    def list_journal_entries(self, date_from, date_to):
        r = self.session.get(self.base + "/v1/journal-entries",
                             params={"from": date_from, "to": date_to}, timeout=30)
        r.raise_for_status()
        return r.json()


class MailPointClient:
    def __init__(self, cfg=None):
        cfg = (cfg or load_config())["mailpoint"]
        self.base = cfg["base_url"]
        self.session = requests.Session()
        self.session.headers["Authorization"] = f"Token {cfg['api_key']}"

    def list_deposits(self, on_or_after, on_or_before):
        r = self.session.get(self.base + "/v1/deposits",
                             params={"depositedOnOrAfter": on_or_after, "depositedOnOrBefore": on_or_before},
                             timeout=30)
        r.raise_for_status()
        return r.json()["deposits"]

    def iter_items(self, deposit_id):
        cursor = None
        while True:
            params = {"cursor": cursor} if cursor else {}
            r = self.session.get(self.base + f"/v1/deposits/{deposit_id}/items", params=params, timeout=30)
            r.raise_for_status()
            body = r.json()
            yield from body["items"]
            cursor = body["nextCursor"]
            if not cursor:
                break
