"""Server-rendered survey surfaces. No frontend build, no third-party assets."""

from __future__ import annotations

import html


def _page(title: str, body: str) -> str:
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="robots" content="noindex">
  <title>{html.escape(title)}</title>
  <style>
    :root {{
      --paper: #f3eee4;
      --ink: #1c1915;
      --muted: #5e564c;
      --line: #e3d7c4;
      --card: #fffdf8;
      --rust: #9a3412;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      background: var(--paper);
      color: var(--ink);
      font: 16px/1.45 "Segoe UI", Helvetica, sans-serif;
    }}
    main {{ max-width: 460px; margin: 40px auto; padding: 0 16px 32px; }}
    .card {{
      background: var(--card);
      border: 1px solid var(--line);
      border-radius: 14px;
      padding: 22px;
    }}
    h1 {{
      font: 500 28px/1.15 Georgia, "Iowan Old Style", Palatino, serif;
      letter-spacing: -0.02em;
      margin: 0 0 8px;
    }}
    p {{ margin: 0 0 12px; }}
    .muted {{ color: var(--muted); }}
    .kicker {{
      font-size: 12px;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      color: var(--rust);
      margin-bottom: 8px;
    }}
    textarea {{
      width: 100%;
      min-height: 120px;
      border: 1px solid var(--line);
      border-radius: 10px;
      padding: 12px;
      font: inherit;
      background: #fff;
      resize: vertical;
    }}
    button {{
      margin-top: 12px;
      background: var(--rust);
      color: white;
      border: 0;
      border-radius: 10px;
      padding: 10px 14px;
      font: 600 15px/1 inherit;
      cursor: pointer;
    }}
    .error {{ color: var(--rust); font-size: 14px; }}
    footer {{ margin-top: 14px; color: #7a7164; font-size: 12px; }}
    a {{ color: var(--rust); }}
    code {{ font-size: 13px; }}
    ul {{ padding-left: 18px; }}
  </style>
</head>
<body>
  <main>{body}</main>
</body>
</html>
"""


def survey_form(token: str, *, error: str | None = None, sandbox: bool = False) -> str:
    error_html = f'<p class="error">{html.escape(error)}</p>' if error else ""
    sandbox_note = (
        "<footer>Sandbox lead. Answers are stored and classified, and excluded from the Halcyon marts.</footer>"
        if sandbox
        else "<footer>Murmur survey. One answer is kept. A repeated submit will not be double-counted.</footer>"
    )
    body = f"""
    <p class="kicker">Murmur</p>
    <form class="card" method="post" action="/s/{html.escape(token)}">
      <h1>How did you hear about us?</h1>
      <p class="muted">One line is enough. A podcast, a private Slack, a person who texted you.</p>
      {error_html}
      <label for="answer">Your answer</label>
      <textarea id="answer" name="answer" required minlength="2" maxlength="2000" placeholder="heard your CEO on Lenny's podcast"></textarea>
      <button type="submit">Send</button>
    </form>
    {sandbox_note}
    """
    return _page("How did you hear about us?", body)


def thank_you(channel: str, source: str) -> str:
    body = f"""
    <div class="card">
      <p class="kicker">Murmur</p>
      <h1>Got it.</h1>
      <p>Filed as <strong>{html.escape(channel)}</strong>, source <strong>{html.escape(source)}</strong>.</p>
      <p class="muted">That is the part a last-touch pixel usually stores as Direct.</p>
    </div>
    """
    return _page("Answer saved", body)


def home_page(*, dashboard_url: str) -> str:
    body = f"""
    <div class="card">
      <p class="kicker">Murmur</p>
      <h1>Dark social attribution</h1>
      <p class="muted">Survey intake for the pipeline your ads platform files under Direct. This service accepts signup and demo-booked webhooks, serves the survey, and classifies the answer.</p>
      <ul>
        <li><a href="/preview">Open the sandbox survey</a></li>
        <li><a href="/health">Health</a></li>
        <li><a href="/docs">OpenAPI</a></li>
        <li><a href="{html.escape(dashboard_url)}">Attribution dashboard</a></li>
      </ul>
      <p class="muted">Embed</p>
      <p><code>&lt;script src="/widget.js" data-token="TOKEN"&gt;&lt;/script&gt;</code></p>
    </div>
    <footer>Synthetic demo defaults to the rules classifier and a mock CRM. No buyer PII is required to run it.</footer>
    """
    return _page("Murmur", body)


def invalid_page() -> str:
    body = """
    <div class="card">
      <p class="kicker">Murmur</p>
      <h1>This link is not valid.</h1>
      <p class="muted">The signature does not match a survey invitation.</p>
    </div>
    """
    return _page("Invalid survey link", body)


WIDGET_JS = """(function () {
  var script = document.currentScript;
  if (!script) return;
  var token = script.getAttribute("data-token");
  if (!token) return;
  var host = script.getAttribute("data-host") || "";
  var frame = document.createElement("iframe");
  frame.title = "How did you hear about us?";
  frame.src = host.replace(/\\/$/, "") + "/s/" + encodeURIComponent(token);
  frame.style.border = "0";
  frame.style.width = "100%";
  frame.style.maxWidth = "460px";
  frame.style.height = "360px";
  frame.style.background = "transparent";
  script.parentNode.insertBefore(frame, script);
})();
"""
