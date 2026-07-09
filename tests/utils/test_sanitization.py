import pytest
from app.utils.sanitization import telegram_markdown_to_html

def test_telegram_markdown_to_html():
    # Test bold
    assert telegram_markdown_to_html("**Hello** world") == "<b>Hello</b> world"
    assert telegram_markdown_to_html("This is **bold** text") == "This is <b>bold</b> text"
    
    # Test escaping HTML
    assert telegram_markdown_to_html("Text with <tag> and &") == "Text with &lt;tag&gt; and &amp;"
    
    # Test bullets
    assert telegram_markdown_to_html("* bullet 1\n* bullet 2") == "• bullet 1\n• bullet 2"
    assert telegram_markdown_to_html("- bullet 1\n- bullet 2") == "• bullet 1\n• bullet 2"
    
    # Test mixed
    raw = "* **Strategy:** Use <tags>."
    assert telegram_markdown_to_html(raw) == "• <b>Strategy:</b> Use &lt;tags&gt;."
    
    # Test empty
    assert telegram_markdown_to_html("") == ""
    assert telegram_markdown_to_html(None) == ""
