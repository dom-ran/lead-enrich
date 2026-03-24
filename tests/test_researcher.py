"""Tests for the researcher module — domain resolution and HTML cleaning."""

from __future__ import annotations

from lead_enrich.researcher import _clean_html, resolve_domain


class TestResolveDomain:
    def test_passthrough_domain(self):
        result = resolve_domain("stripe.com")
        assert result == ["stripe.com"]

    def test_passthrough_url(self):
        result = resolve_domain("https://stripe.com")
        assert result == ["https://stripe.com"]

    def test_generates_candidates(self):
        result = resolve_domain("Stripe")
        assert "stripe.com" in result
        assert "stripe.io" in result
        assert len(result) >= 3

    def test_strips_whitespace(self):
        result = resolve_domain("  Notion  ")
        assert "notion.com" in result

    def test_handles_special_chars(self):
        result = resolve_domain("My Company!")
        assert "mycompany.com" in result


class TestCleanHtml:
    def test_strips_tags(self):
        html = "<html><body><p>Hello <b>world</b></p></body></html>"
        text = _clean_html(html)
        assert "Hello" in text
        assert "world" in text
        assert "<" not in text

    def test_removes_scripts(self):
        html = "<html><body><script>alert('x')</script><p>Content</p></body></html>"
        text = _clean_html(html)
        assert "alert" not in text
        assert "Content" in text

    def test_removes_styles(self):
        html = "<html><head><style>body{color:red}</style></head><body>Text</body></html>"
        text = _clean_html(html)
        assert "color" not in text
        assert "Text" in text

    def test_truncates(self):
        html = "<p>" + "x" * 20_000 + "</p>"
        text = _clean_html(html, max_chars=100)
        assert len(text) <= 100

    def test_collapses_whitespace(self):
        html = "<p>Hello     world</p>"
        text = _clean_html(html)
        assert "Hello world" in text
