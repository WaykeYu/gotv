def _fetch_text(self, url, referer=None, timeout=15, retries=2):
        hdrs = {
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Upgrade-Insecure-Requests": "1",
        }
        if referer:
            hdrs["Referer"] = referer

        for attempt in range(retries + 1):
            try:
                resp = self.session.get(
                    url, headers=hdrs, timeout=timeout, allow_redirects=True
                )
                resp.encoding = resp.apparent_encoding or "utf-8"
                text = resp.text or ""
                if resp.status_code == 200 and "Just a moment" not in text and "cf-mitigation" not in text:
                    return text
                if resp.status_code in (403, 429, 503) and attempt < retries:
                    continue
                return ""
            except Exception:
                if attempt >= retries:
                    return ""
        return ""
