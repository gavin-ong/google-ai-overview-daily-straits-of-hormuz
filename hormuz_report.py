import os
import re
import smtplib
import requests
import html

from datetime import datetime
from zoneinfo import ZoneInfo
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText


QUERY = "straits of hormuz situation now"


# ============================================================
# GOOGLE / SERPAPI
# ============================================================

def get_ai_overview():

    params = {
        "engine": "google",
        "q": QUERY,
        "location": "Singapore",
        "hl": "en",
        "gl": "sg",
        "api_key": os.environ["SERPAPI_KEY"]
    }

    response = requests.get(
        "https://serpapi.com/search.json",
        params=params,
        timeout=60
    )

    response.raise_for_status()

    data = response.json()

    if "ai_overview" not in data:
        raise RuntimeError(
            "Google did not return an AI Overview "
            "for this search."
        )

    return data["ai_overview"]


# ============================================================
# TEXT FORMATTING
# ============================================================

def format_google_text(text):

    if not text:
        return ""

    # Protect everything from HTML injection first
    text = html.escape(str(text))

    # Convert Google's highlight markers into bold HTML
    text = text.replace(
        "[Highlight start]",
        "<strong>"
    )

    text = text.replace(
        "[Highlight end]",
        "</strong>"
    )

    # Remove any unmatched highlight markers
    text = text.replace(
        "[Highlight]",
        ""
    )

    return text


# ============================================================
# INLINE LINKS
# ============================================================

def append_snippet_links(text_html, snippet_links):

    if not snippet_links:
        return text_html

    links = []

    for item in snippet_links:

        if not isinstance(item, dict):
            continue

        label = item.get("text", "")
        link = item.get("link", "")

        if not label or not link:
            continue

        safe_label = html.escape(str(label))

        safe_link = html.escape(
            str(link),
            quote=True
        )

        links.append(
            f'<a href="{safe_link}" '
            f'style="color:#1a73e8;'
            f'text-decoration:none;">'
            f'{safe_label}</a>'
        )

    if links:

        return (
            text_html
            + "<br><span style=\"color:#5f6368;\">"
            + " · ".join(links)
            + "</span>"
        )

    return text_html


# ============================================================
# AI OVERVIEW BLOCK RENDERING
# ============================================================

def render_text_blocks(ai):

    blocks = ai.get(
        "text_blocks",
        []
    )

    output = []

    for block in blocks:

        if not isinstance(block, dict):
            continue

        block_type = block.get(
            "type",
            ""
        )

        # ----------------------------------------------------
        # PARAGRAPH
        # ----------------------------------------------------

        if block_type == "paragraph":

            snippet = block.get(
                "snippet",
                ""
            )

            if snippet:

                output.append(
                    '<p style="'
                    'margin:0 0 18px 0;'
                    'line-height:1.6;">'
                    f'{format_google_text(snippet)}'
                    '</p>'
                )

        # ----------------------------------------------------
        # HEADING
        # ----------------------------------------------------

        elif block_type == "heading":

            snippet = block.get(
                "snippet",
                ""
            )

            if snippet:

                output.append(
                    '<h2 style="'
                    'font-size:20px;'
                    'font-weight:600;'
                    'margin:28px 0 14px 0;'
                    'color:#202124;">'
                    f'{format_google_text(snippet)}'
                    '</h2>'
                )

        # ----------------------------------------------------
        # LIST
        # ----------------------------------------------------

        elif block_type == "list":

            list_items = block.get(
                "list",
                []
            )

            rendered_items = []

            for item in list_items:

                if not isinstance(item, dict):
                    continue

                snippet = item.get(
                    "snippet",
                    ""
                )

                if not snippet:
                    continue

                text_html = format_google_text(
                    snippet
                )

                text_html = append_snippet_links(
                    text_html,
                    item.get(
                        "snippet_links",
                        []
                    )
                )

                rendered_items.append(
                    '<li style="'
                    'margin-bottom:12px;'
                    'padding-left:3px;">'
                    f'{text_html}'
                    '</li>'
                )

            if rendered_items:

                output.append(
                    '<ul style="'
                    'margin:0 0 20px 20px;'
                    'padding-left:15px;'
                    'line-height:1.6;">'
                    + "".join(rendered_items)
                    + '</ul>'
                )

        # ----------------------------------------------------
        # FALLBACK
        # ----------------------------------------------------

        else:

            snippet = block.get(
                "snippet",
                ""
            )

            if snippet:

                output.append(
                    '<p style="'
                    'margin:0 0 18px 0;'
                    'line-height:1.6;">'
                    f'{format_google_text(snippet)}'
                    '</p>'
                )

    return "".join(output)


# ============================================================
# SOURCES
# ============================================================

def render_sources(ai):

    references = ai.get(
        "references",
        []
    )

    if not references:
        return ""

    items = []

    for ref in references:

        if not isinstance(ref, dict):
            continue

        title = ref.get(
            "title",
            "Source"
        )

        link = ref.get(
            "link",
            ""
        )

        source = ref.get(
            "source",
            ""
        )

        safe_title = html.escape(
            str(title)
        )

        safe_source = html.escape(
            str(source)
        )

        if link:

            safe_link = html.escape(
                str(link),
                quote=True
            )

            title_html = (
                f'<a href="{safe_link}" '
                f'style="'
                f'color:#1a73e8;'
                f'text-decoration:none;">'
                f'{safe_title}'
                f'</a>'
            )

        else:

            title_html = safe_title

        source_html = ""

        if safe_source:

            source_html = (
                '<div style="'
                'font-size:12px;'
                'color:#70757a;'
                'margin-top:2px;">'
                f'{safe_source}'
                '</div>'
            )

        items.append(
            '<li style="'
            'margin-bottom:10px;">'
            f'{title_html}'
            f'{source_html}'
            '</li>'
        )

    if not items:
        return ""

    return (
        '<h2 style="'
        'font-size:20px;'
        'font-weight:600;'
        'margin:30px 0 14px 0;'
        'color:#202124;">'
        'Sources'
        '</h2>'

        '<ul style="'
        'margin:0 0 20px 20px;'
        'padding-left:15px;">'

        + "".join(items)

        + '</ul>'
    )


# ============================================================
# BUILD EMAIL
# ============================================================

def build_email(ai):

    narrative = render_text_blocks(ai)

    if not narrative:

        raise RuntimeError(
            "AI Overview was returned, but "
            "no text blocks could be extracted."
        )

    sources = render_sources(ai)

    now = datetime.now(
        ZoneInfo("Asia/Singapore")
    )

    captured = now.strftime(
        "%d %b %Y, %I:%M %p SGT"
    )

    return f"""
    <div style="
        font-family:
        Arial,
        Helvetica,
        sans-serif;
        max-width:800px;
        color:#202124;
        line-height:1.6;
        font-size:15px;
    ">

        <div style="
            font-size:22px;
            font-weight:600;
            margin-bottom:4px;
            color:#202124;
        ">
            Google AI Overview
        </div>

        <div style="
            color:#5f6368;
            font-size:13px;
            margin-bottom:26px;
        ">

            Search:
            <strong>{html.escape(QUERY)}</strong>
            <br>

            Captured:
            {captured}

        </div>

        {narrative}

        {sources}

        <hr style="
            border:0;
            border-top:1px solid #dadce0;
            margin-top:32px;
        ">

        <p style="
            color:#70757a;
            font-size:12px;
            margin-top:12px;
        ">

            Automatically retrieved from
            Google Search AI Overview
            using SerpApi.

        </p>

    </div>
    """


# ============================================================
# SEND THROUGH GMAIL
# ============================================================

def send_email(body):

    gmail_address = os.environ[
        "GMAIL_ADDRESS"
    ]

    gmail_password = os.environ[
        "GMAIL_APP_PASSWORD"
    ]

    report_email = os.environ[
        "REPORT_EMAIL"
    ]

    now = datetime.now(
        ZoneInfo("Asia/Singapore")
    )

    date_text = now.strftime(
        "%d %b %Y"
    )

    message = MIMEMultipart(
        "alternative"
    )

    message["Subject"] = (
        f"Strait of Hormuz Situation | "
        f"{date_text}"
    )

    message["From"] = gmail_address

    message["To"] = report_email

    message.attach(
        MIMEText(
            body,
            "html",
            "utf-8"
        )
    )

    with smtplib.SMTP_SSL(
        "smtp.gmail.com",
        465,
        timeout=60
    ) as server:

        server.login(
            gmail_address,
            gmail_password
        )

        server.sendmail(
            gmail_address,
            report_email,
            message.as_string()
        )


# ============================================================
# MAIN
# ============================================================

def main():

    print(
        "Retrieving Google AI Overview..."
    )

    ai = get_ai_overview()

    blocks = ai.get(
        "text_blocks",
        []
    )

    references = ai.get(
        "references",
        []
    )

    print(
        f"Found {len(blocks)} "
        "AI Overview text blocks."
    )

    print(
        f"Found {len(references)} "
        "references."
    )

    print(
        "Formatting AI Overview..."
    )

    body = build_email(ai)

    print(
        "Sending report..."
    )

    send_email(body)

    print(
        "Report sent successfully."
    )


if __name__ == "__main__":
    main()
