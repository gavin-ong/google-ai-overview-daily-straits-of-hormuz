import os
import time
import smtplib
import requests
import html

from datetime import datetime
from zoneinfo import ZoneInfo
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText


# ============================================================
# CONFIGURATION
# ============================================================

QUERY = "straits of hormuz situation now"

SERPAPI_SEARCH_URL = "https://serpapi.com/search.json"

MAX_AI_OVERVIEW_ATTEMPTS = 5

RETRY_WAIT_SECONDS = 60

REQUEST_TIMEOUT_SECONDS = 90


# ============================================================
# SERPAPI REQUEST HELPERS
# ============================================================

def request_json(url, params=None):
    """
    Send a GET request and return the decoded JSON response.
    Raises an exception for HTTP failures or invalid JSON.
    """

    response = requests.get(
        url,
        params=params,
        timeout=REQUEST_TIMEOUT_SECONDS
    )

    response.raise_for_status()

    return response.json()


def has_text_blocks(ai_overview):
    """
    Return True only when the AI Overview contains at least one
    usable text block.
    """

    if not isinstance(ai_overview, dict):
        return False

    text_blocks = ai_overview.get("text_blocks", [])

    return (
        isinstance(text_blocks, list)
        and len(text_blocks) > 0
    )


def follow_ai_overview_link(serpapi_link, api_key, attempt_number):
    """
    Follow SerpApi's dedicated Google AI Overview endpoint.
    """

    if not serpapi_link:
        return None

    print(
        f"AI Overview follow-up attempt "
        f"{attempt_number}/{MAX_AI_OVERVIEW_ATTEMPTS}..."
    )

    follow_up_data = request_json(
        serpapi_link,
        params={
            "api_key": api_key
        }
    )

    # The dedicated endpoint may return text_blocks at the
    # top level.
    if has_text_blocks(follow_up_data):
        return follow_up_data

    # It may instead return another ai_overview object.
    nested_ai_overview = follow_up_data.get("ai_overview")

    if has_text_blocks(nested_ai_overview):
        return nested_ai_overview

    # Preserve a refreshed SerpApi link if one is provided.
    if isinstance(nested_ai_overview, dict):
        return nested_ai_overview

    return follow_up_data


# ============================================================
# GOOGLE AI OVERVIEW RETRIEVAL
# ============================================================

def get_ai_overview():
    """
    Retrieve the Google AI Overview.

    Flow:
    1. Perform a normal Google Search API request.
    2. Return immediately if text_blocks are present.
    3. If SerpApi supplies serpapi_link/page_token, follow the
       dedicated Google AI Overview endpoint.
    4. Retry up to five times, with 60 seconds between attempts.
    5. Return only after actual text_blocks are available.
    """

    api_key = os.environ["SERPAPI_KEY"]

    search_params = {
        "engine": "google",
        "q": QUERY,
        "location": "Singapore",
        "google_domain": "google.com",
        "hl": "en",
        "gl": "sg",
        "device": "desktop",
        "api_key": api_key
    }

    print("Running initial Google search through SerpApi...")

    search_data = request_json(
        SERPAPI_SEARCH_URL,
        params=search_params
    )

    ai_overview = search_data.get("ai_overview")

    if not isinstance(ai_overview, dict):
        raise RuntimeError(
            "Google Search did not return an ai_overview object."
        )

    initial_blocks = ai_overview.get("text_blocks", [])
    initial_references = ai_overview.get("references", [])

    print(
        f"Initial response contains "
        f"{len(initial_blocks)} text blocks and "
        f"{len(initial_references)} references."
    )

    # Case A:
    # Google Search returned the complete AI Overview directly.
    if has_text_blocks(ai_overview):
        print(
            "Complete AI Overview was returned "
            "in the initial Google search."
        )

        return ai_overview

    # Case B:
    # Google Search returned only a page token and dedicated
    # SerpApi link.
    serpapi_link = ai_overview.get("serpapi_link")

    if not serpapi_link:
        page_token = ai_overview.get("page_token")

        if page_token:
            serpapi_link = SERPAPI_SEARCH_URL

    current_ai_overview = ai_overview

    for attempt in range(
        1,
        MAX_AI_OVERVIEW_ATTEMPTS + 1
    ):
        current_link = current_ai_overview.get(
            "serpapi_link",
            serpapi_link
        )

        page_token = current_ai_overview.get("page_token")

        if current_link and "engine=google_ai_overview" in current_link:

            result = follow_ai_overview_link(
                current_link,
                api_key,
                attempt
            )

        elif page_token:

            print(
                f"AI Overview page-token attempt "
                f"{attempt}/{MAX_AI_OVERVIEW_ATTEMPTS}..."
            )

            result = request_json(
                SERPAPI_SEARCH_URL,
                params={
                    "engine": "google_ai_overview",
                    "page_token": page_token,
                    "api_key": api_key
                }
            )

        else:

            raise RuntimeError(
                "SerpApi returned an incomplete AI Overview "
                "without text_blocks, serpapi_link or page_token."
            )

        if has_text_blocks(result):

            blocks = result.get("text_blocks", [])
            references = result.get("references", [])

            print(
                f"AI Overview is ready: "
                f"{len(blocks)} text blocks and "
                f"{len(references)} references."
            )

            return result

        nested_result = result.get("ai_overview")

        if has_text_blocks(nested_result):

            blocks = nested_result.get("text_blocks", [])
            references = nested_result.get("references", [])

            print(
                f"AI Overview is ready: "
                f"{len(blocks)} text blocks and "
                f"{len(references)} references."
            )

            return nested_result

        if isinstance(nested_result, dict):
            current_ai_overview = nested_result

        elif isinstance(result, dict):
            current_ai_overview = result

        print(
            f"AI Overview text is not ready after "
            f"attempt {attempt}."
        )

        if attempt < MAX_AI_OVERVIEW_ATTEMPTS:

            print(
                f"Waiting {RETRY_WAIT_SECONDS} seconds "
                "before retrying..."
            )

            time.sleep(RETRY_WAIT_SECONDS)

    raise RuntimeError(
        "Google AI Overview did not return extractable text "
        f"after {MAX_AI_OVERVIEW_ATTEMPTS} attempts."
    )


# ============================================================
# TEXT FORMATTING
# ============================================================

def format_google_text(text):
    """
    Escape unsafe HTML and convert Google's highlight markers
    into bold HTML.
    """

    if not text:
        return ""

    formatted = html.escape(str(text))

    formatted = formatted.replace(
        "[Highlight start]",
        "<strong>"
    )

    formatted = formatted.replace(
        "[Highlight end]",
        "</strong>"
    )

    formatted = formatted.replace(
        "[Highlight]",
        ""
    )

    return formatted


# ============================================================
# INLINE LINKS
# ============================================================

def append_snippet_links(text_html, snippet_links):
    """
    Add any links supplied with a paragraph or list item.
    """

    if not snippet_links:
        return text_html

    rendered_links = []

    for item in snippet_links:

        if not isinstance(item, dict):
            continue

        label = (
            item.get("text")
            or item.get("title")
            or "Source"
        )

        link = item.get("link", "")

        if not link:
            continue

        safe_label = html.escape(str(label))

        safe_link = html.escape(
            str(link),
            quote=True
        )

        rendered_links.append(
            f'<a href="{safe_link}" '
            f'style="color:#1a73e8;'
            f'text-decoration:none;">'
            f'{safe_label}</a>'
        )

    if not rendered_links:
        return text_html

    return (
        text_html
        + '<br><span style="'
        + 'color:#5f6368;font-size:13px;">'
        + " · ".join(rendered_links)
        + "</span>"
    )


# ============================================================
# AI OVERVIEW TEXT BLOCK RENDERING
# ============================================================

def render_text_blocks(ai_overview):
    """
    Convert SerpApi text_blocks into email-friendly HTML.
    """

    blocks = ai_overview.get("text_blocks", [])

    output = []

    for block in blocks:

        if not isinstance(block, dict):
            continue

        block_type = block.get("type", "")

        snippet = block.get("snippet", "")

        # ----------------------------------------------------
        # PARAGRAPH
        # ----------------------------------------------------

        if block_type == "paragraph":

            if not snippet:
                continue

            paragraph_html = format_google_text(snippet)

            paragraph_html = append_snippet_links(
                paragraph_html,
                block.get("snippet_links", [])
            )

            output.append(
                '<p style="'
                'margin:0 0 18px 0;'
                'line-height:1.6;">'
                f'{paragraph_html}'
                '</p>'
            )

        # ----------------------------------------------------
        # HEADING
        # ----------------------------------------------------

        elif block_type == "heading":

            if not snippet:
                continue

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

            list_items = block.get("list", [])

            rendered_items = []

            for item in list_items:

                if not isinstance(item, dict):
                    continue

                item_snippet = item.get("snippet", "")

                if not item_snippet:
                    continue

                item_html = format_google_text(
                    item_snippet
                )

                item_html = append_snippet_links(
                    item_html,
                    item.get("snippet_links", [])
                )

                rendered_items.append(
                    '<li style="'
                    'margin-bottom:12px;'
                    'padding-left:3px;">'
                    f'{item_html}'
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
        # OTHER BLOCK TYPES
        # ----------------------------------------------------

        elif snippet:

            fallback_html = format_google_text(
                snippet
            )

            fallback_html = append_snippet_links(
                fallback_html,
                block.get("snippet_links", [])
            )

            output.append(
                '<p style="'
                'margin:0 0 18px 0;'
                'line-height:1.6;">'
                f'{fallback_html}'
                '</p>'
            )

    return "".join(output)


# ============================================================
# REFERENCES
# ============================================================

def render_sources(ai_overview):
    """
    Render Google AI Overview references as clickable links.
    """

    references = ai_overview.get("references", [])

    if not references:
        return ""

    rendered_items = []

    for reference in references:

        if not isinstance(reference, dict):
            continue

        title = (
            reference.get("title")
            or reference.get("source")
            or "Source"
        )

        source = reference.get("source", "")

        link = reference.get("link", "")

        safe_title = html.escape(str(title))

        safe_source = html.escape(str(source))

        if link:

            safe_link = html.escape(
                str(link),
                quote=True
            )

            title_html = (
                f'<a href="{safe_link}" '
                f'style="color:#1a73e8;'
                f'text-decoration:none;">'
                f'{safe_title}</a>'
            )

        else:

            title_html = safe_title

        source_html = ""

        if (
            safe_source
            and safe_source.lower() != safe_title.lower()
        ):
            source_html = (
                '<div style="'
                'font-size:12px;'
                'color:#70757a;'
                'margin-top:2px;">'
                f'{safe_source}'
                '</div>'
            )

        rendered_items.append(
            '<li style="margin-bottom:10px;">'
            f'{title_html}'
            f'{source_html}'
            '</li>'
        )

    if not rendered_items:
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
        + "".join(rendered_items)
        + '</ul>'
    )


# ============================================================
# BUILD EMAIL
# ============================================================

def build_email(ai_overview):
    """
    Build the final formatted HTML email.
    """

    narrative = render_text_blocks(ai_overview)

    if not narrative:
        raise RuntimeError(
            "Google AI Overview was retrieved, but no usable "
            "text could be rendered."
        )

    sources = render_sources(ai_overview)

    now = datetime.now(
        ZoneInfo("Asia/Singapore")
    )

    captured = now.strftime(
        "%d %b %Y, %I:%M %p SGT"
    )

    return f"""
    <div style="
        font-family:Arial,Helvetica,sans-serif;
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
            Automatically retrieved from Google Search
            AI Overview using SerpApi.
        </p>

    </div>
    """


# ============================================================
# SEND THROUGH GMAIL
# ============================================================

def send_email(body):
    """
    Send the HTML report through Gmail SMTP.
    """

    gmail_address = os.environ["GMAIL_ADDRESS"]

    gmail_password = os.environ[
        "GMAIL_APP_PASSWORD"
    ]

    report_email = os.environ["REPORT_EMAIL"]

    now = datetime.now(
        ZoneInfo("Asia/Singapore")
    )

    date_text = now.strftime("%d %b %Y")

    message = MIMEMultipart("alternative")

    message["Subject"] = (
        f"Strait of Hormuz Situation | {date_text}"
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
    """
    Retrieve, format and send the daily report.
    """

    print("Retrieving Google AI Overview...")

    ai_overview = get_ai_overview()

    text_blocks = ai_overview.get(
        "text_blocks",
        []
    )

    references = ai_overview.get(
        "references",
        []
    )

    print(
        f"Found {len(text_blocks)} "
        "AI Overview text blocks."
    )

    print(
        f"Found {len(references)} references."
    )

    print("Formatting AI Overview...")

    body = build_email(ai_overview)

    print("Sending report...")

    send_email(body)

    print("Report sent successfully.")


if __name__ == "__main__":
    main()
