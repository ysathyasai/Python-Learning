"""Real Chromium regression for the local demo, not a full accessibility audit."""
import re
import shutil
from threading import Thread

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

from app import app


def colors(value):
    return [tuple(int(c) for c in numbers)
            for numbers in re.findall(r"rgb\((\d+), (\d+), (\d+)\)", value)]


def contrast(a, b):
    def luminance(rgb):
        channels = [value / 255 for value in rgb]
        linear = [value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4
                  for value in channels]
        return sum(weight * value for weight, value in zip((0.2126, 0.7152, 0.0722), linear))
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def style(page, selector, property_name):
    return page.locator(selector).first.evaluate("(element, key) => getComputedStyle(element)[key]", property_name)


def run():
    executable = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
    if not executable:
        raise RuntimeError("The test needs Chrome or Chromium on PATH")
    server = make_server("127.0.0.1", 0, app)
    worker = Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        with sync_playwright() as driver:
            browser = driver.chromium.launch(executable_path=executable, headless=True)
            minima = []
            for width in (320, 1200):
                page = browser.new_page(viewport={"width": width, "height": 700})
                page.goto(f"http://127.0.0.1:{server.server_port}/")
                page.locator("#message-input").fill("Hello")
                page.locator("#send-message").click()
                page.locator(".message.bot").nth(1).wait_for()
                for dark in (False, True):
                    if dark:
                        page.locator("#mode-toggle").click()
                    header = colors(style(page, ".topbar", "backgroundImage"))
                    if not header:
                        header = colors(style(page, ".topbar", "backgroundColor"))
                    assert header, "no measurable opaque header colors"
                    title = colors(style(page, ".title", "color"))[0]
                    subtitle = colors(style(page, ".topbar .muted", "color"))[0]
                    arrow = colors(style(page, "#send-message", "color"))[0]
                    send_fill = colors(style(page, "#send-message", "backgroundColor"))[0]
                    shell = colors(style(page, ".chat-shell", "backgroundColor"))[0]
                    send_boundary = (colors(style(page, "#send-message", "borderTopColor"))[0]
                                     if style(page, "#send-message", "borderTopWidth") != "0px" else send_fill)
                    timestamp = colors(style(page, ".message.user .time", "color"))[0]
                    bubble = colors(style(page, ".message.user", "backgroundColor"))[0]
                    results = (min(contrast(title, bg) for bg in header),
                               min(contrast(subtitle, bg) for bg in header),
                               contrast(arrow, send_fill), contrast(send_boundary, shell),
                               contrast(timestamp, bubble))
                    print(f"WIDTH {width} THEME {'dark' if dark else 'light'}: "
                          f"title/subtitle/icon/boundary/time {tuple(round(v, 2) for v in results)}", flush=True)
                    minima.append(results)

                    page.locator("#mode-toggle").focus()
                    page.keyboard.press("Tab")
                    assert page.locator("#message-input").evaluate("(el) => el === document.activeElement")
                    page.keyboard.press("Tab")
                    assert page.locator("#send-message").evaluate("(el) => el === document.activeElement")
                    assert style(page, "#send-message", "outlineStyle") == "solid"
                    ring = colors(style(page, "#send-message", "outlineColor"))[0]
                    assert contrast(ring, shell) >= 3.0
                    if width == 320:
                        box = page.locator("#send-message").bounding_box()
                        assert box["width"] >= 44 and box["height"] >= 44 and box["x"] + box["width"] <= width
                if width == 320:
                    positions = page.evaluate("""() => {
                        const list = document.getElementById('messages');
                        for (let i = 0; i < 30; i++) appendMessage('Earlier message ' + i);
                        list.scrollTop = 100;
                        const reading = list.scrollTop;
                        appendMessage('New bot reply');
                        const afterReply = list.scrollTop;
                        list.scrollTop = list.scrollHeight - list.clientHeight - 10;
                        appendMessage('Another reply');
                        const afterFollow = list.scrollHeight - list.clientHeight - list.scrollTop;
                        list.scrollTop = 100;
                        appendMessage('New message from user', 'user');
                        const afterSend = list.scrollHeight - list.clientHeight - list.scrollTop;
                        return { reading, afterReply, afterFollow, afterSend };
                    }""")
                    assert positions == {"reading": 100, "afterReply": 100, "afterFollow": 0, "afterSend": 0}, positions
                    print("Chromium kept earlier chat history in view and followed the latest when intended.")
                page.close()
            browser.close()
            assert all(all(value >= minimum for value, minimum in zip(row, (4.5, 4.5, 3.0, 3.0, 4.5)))
                       for row in minima), "target contrast below minimum"
            print("Chromium verified chatbot contrast, composer keyboard order and the 320 px Send target.")
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=5)


if __name__ == "__main__":
    run()
