import os
import time
import html
import smtplib
import requests

from datetime import datetime
from zoneinfo import ZoneInfo
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText


# ============================================================
# CONFIGURATION
# ============================================================

QUERY = "
Monitor the latest developments affecting the Strait of Hormuz. Focus on developments relevant to shipping and logistics.

Review current information available to you and prepare a concise management briefing covering:

Situation: Significant developments since the previous update.
Maritime security: Incidents, threats, navigation restrictions or official maritime advisories.
Shipping lines: Important operational or routing changes affecting carriers.
Freight impact: Changes or expected impact on ocean freight rates, bunker costs, war-risk premiums, insurance, vessel capacity and transit times.
Supply-chain impact: Potential impact on Middle East, Asia-Europe and Singapore-related cargo flows.
Risk rating: GREEN / AMBER / RED with a short explanation.
Recommended actions for PIL Logistics: List actions we should consider for customers, carriers, routing, pricing and operations.
Changes since previous report: Clearly identify what is new, worsening, improving or unchanged.

Prioritize authoritative and recent information. Clearly distinguish confirmed information from unconfirmed reporting. Include the source and timestamp for material developments.

Keep the briefing concise and suitable for senior-management review.
"

SERPAPI_SEARCH_URL = "https://serpapi.com/search.json"

# Each retry cycle performs:
# 1. A completely fresh Google search with no_cache=true.
# 2. An immediate AI Overview follow-up using the fresh token.
MAX_FRESH_SEARCH_CYCLES = 5

# Wait only after an entire fresh-token cycle fails.
RETRY_WAIT_SECONDS = 10

REQUEST_TIMEOUT_SECONDS = 90


# ============================================================
# HTTP HELPERS
# ============================================================

def request_json(url, params=None):
    """
    Send a GET request and return the decoded JSON response.
    """

    response = requests.get(
        url,
        params=params,
        timeout=REQUEST_TIMEOUT_SECONDS
    )

    response.raise_for_status()

    try:
        return response.json()

    except ValueError as error:
        raise RuntimeError(
            "SerpApi returned a response that was not valid JSON."
        ) from error


def has_text_blocks(ai_overview):
    """
    Return True when the AI Overview contains at least one
    extractable text block.
    """

    if not isinstance(ai_overview, dict):
        return False

    text_blocks = ai_overview.get(
        "text_blocks",
        []
    )

    return (
        isinstance(text_blocks, list)
        and len(text_blocks) > 0
    )


def get_ai_overview_state(result):
    """
    Return SerpApi's AI Overview state where available.
    """

    if not isinstance(result, dict):
        return "Unknown"

    search_information = result.get(
        "search_information",
        {}
    )

    if not isinstance(search_information, dict):
        return "Unknown"

    return search_information.get(
        "ai_overview_state",
        "Unknown"
    )


# ============================================================
# FRESH GOOGLE SEARCH
# ============================================================

def run_fresh_google_search(
    api_key,
    cycle_number
):
    """
    Run a completely fresh Google search.

    no_cache=true prevents SerpApi from returning an old result
    containing an expired Google AI Overview page token.
    """

    print(
        f"Fresh Google search cycle "
        f"{cycle_number}/{MAX_FRESH_SEARCH_CYCLES}..."
    )

    params = {
        "engine": "google",
        "q": QUERY,
        "location": "Singapore",
        "google_domain": "google.com",
        "hl": "en",
        "gl": "sg",
        "device": "desktop",
        "no_cache": "true",
        "api_key": api_key
    }

    result = request_json(
        SERPAPI_SEARCH_URL,
        params=params
    )

    metadata = result.get(
        "search_metadata",
        {}
    )

    if isinstance(metadata, dict):

        print(
            "Fresh Google search ID: "
            + str(
                metadata.get(
                    "id",
                    "Unavailable"
                )
            )
        )

        print(
            "Fresh Google search status: "
            + str(
                metadata.get(
                    "status",
                    "Unknown"
                )
            )
        )

    return result


# ============================================================
# DEDICATED GOOGLE AI OVERVIEW REQUEST
# ============================================================

def request_ai_overview_immediately(
    api_key,
    ai_overview,
    cycle_number
):
    """
    Immediately use the fresh AI Overview token returned by
    the current Google search.

    The token must not be delayed or reused in another cycle.
    """

    serpapi_link = ai_overview.get(
        "serpapi_link"
    )

    page_token = ai_overview.get(
        "page_token"
    )

    print(
        f"Cycle {cycle_number}: immediately requesting "
        "the dedicated Google AI Overview endpoint..."
    )

    if serpapi_link:

        result = request_json(
            serpapi_link,
            params={
                "api_key": api_key
            }
        )

    elif page_token:

        result = request_json(
            SERPAPI_SEARCH_URL,
            params={
                "engine": "google_ai_overview",
                "page_token": page_token,
                "api_key": api_key
            }
        )

    else:

        print(
            f"Cycle {cycle_number}: no serpapi_link or "
            "page_token was returned."
        )

        return None

    metadata = result.get(
        "search_metadata",
        {}
    )

    if isinstance(metadata, dict):

        print(
            "AI Overview follow-up search ID: "
            + str(
                metadata.get(
                    "id",
                    "Unavailable"
                )
            )
        )

        print(
            "AI Overview follow-up status: "
            + str(
                metadata.get(
                    "status",
                    "Unknown"
                )
            )
        )

    print(
        "AI Overview state: "
        + str(
            get_ai_overview_state(
                result
            )
        )
    )

    error_message = result.get(
        "error"
    )

    if error_message:

        print(
            "SerpApi AI Overview message: "
            + str(error_message)
        )

    return result


# ============================================================
# GOOGLE AI OVERVIEW RETRIEVAL
# ============================================================

def get_ai_overview():
    """
    Retrieve a populated Google AI Overview.

    Every retry cycle uses:
    1. A completely fresh no-cache Google search.
    2. A completely new page token.
    3. An immediate AI Overview follow-up request.

    Expired or empty tokens are discarded and never reused.
    """

    api_key = os.environ[
        "SERPAPI_KEY"
    ]

    for cycle in range(
        1,
        MAX_FRESH_SEARCH_CYCLES + 1
    ):

        search_result = (
            run_fresh_google_search(
                api_key,
                cycle
            )
        )

        ai_overview = search_result.get(
            "ai_overview"
        )

        # ----------------------------------------------------
        # CASE 1:
        # The normal Google search returned the completed
        # AI Overview directly.
        # ----------------------------------------------------

        if has_text_blocks(
            ai_overview
        ):

            text_blocks = ai_overview.get(
                "text_blocks",
                []
            )

            references = ai_overview.get(
                "references",
                []
            )

            print(
                f"Cycle {cycle}: complete AI Overview "
                "returned directly."
            )

            print(
                f"Retrieved {len(text_blocks)} text blocks "
                f"and {len(references)} references."
            )

            return ai_overview

        # ----------------------------------------------------
        # CASE 2:
        # The normal search returned a fresh page token or
        # dedicated SerpApi link.
        # ----------------------------------------------------

        if isinstance(
            ai_overview,
            dict
        ):

            has_follow_up = bool(
                ai_overview.get(
                    "serpapi_link"
                )
                or ai_overview.get(
                    "page_token"
                )
            )

            if has_follow_up:

                follow_up_result = (
                    request_ai_overview_immediately(
                        api_key,
                        ai_overview,
                        cycle
                    )
                )

                # The dedicated endpoint may return text_blocks
                # at the top level.
                if has_text_blocks(
                    follow_up_result
                ):

                    text_blocks = (
                        follow_up_result.get(
                            "text_blocks",
                            []
                        )
                    )

                    references = (
                        follow_up_result.get(
                            "references",
                            []
                        )
                    )

                    print(
                        f"Cycle {cycle}: completed AI Overview "
                        "retrieved using the fresh token."
                    )

                    print(
                        f"Retrieved {len(text_blocks)} "
                        f"text blocks and "
                        f"{len(references)} references."
                    )

                    return follow_up_result

                # Some dedicated endpoint responses contain
                # another nested ai_overview object.
                if isinstance(
                    follow_up_result,
                    dict
                ):

                    nested_ai_overview = (
                        follow_up_result.get(
                            "ai_overview"
                        )
                    )

                    if has_text_blocks(
                        nested_ai_overview
                    ):

                        text_blocks = (
                            nested_ai_overview.get(
                                "text_blocks",
                                []
                            )
                        )

                        references = (
                            nested_ai_overview.get(
                                "references",
                                []
                            )
                        )

                        print(
                            f"Cycle {cycle}: completed nested "
                            "AI Overview retrieved using the "
                            "fresh token."
                        )

                        print(
                            f"Retrieved {len(text_blocks)} "
                            f"text blocks and "
                            f"{len(references)} references."
                        )

                        return nested_ai_overview

                print(
                    f"Cycle {cycle}: the fresh token did not "
                    "return extractable AI Overview text."
                )

            else:

                print(
                    f"Cycle {cycle}: AI Overview did not "
                    "contain text_blocks, serpapi_link or "
                    "page_token."
                )

        else:

            print(
                f"Cycle {cycle}: the fresh Google search did "
                "not return an ai_overview object."
            )

        # The current token is no longer reused.
        print(
            f"Cycle {cycle}: discarding the current token."
        )

        if cycle < MAX_FRESH_SEARCH_CYCLES:

            print(
                f"Waiting {RETRY_WAIT_SECONDS} seconds before "
                "performing a new no-cache Google search..."
            )

            time.sleep(
                RETRY_WAIT_SECONDS
            )

    raise RuntimeError(
        "Google AI Overview did not return extractable text "
        f"after {MAX_FRESH_SEARCH_CYCLES} fresh-search cycles."
    )


# ============================================================
# GOOGLE TEXT FORMATTING
# ============================================================

def format_google_text(text):
    """
    Escape unsafe HTML and convert Google's highlight markers
    into bold HTML.
    """

    if not text:
        return ""

    formatted = html.escape(
        str(text)
    )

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

def append_snippet_links(
    text_html,
    snippet_links
):
    """
    Append hyperlinks supplied with a paragraph or list item.
    """

    if not snippet_links:
        return text_html

    rendered_links = []

    for item in snippet_links:

        if not isinstance(
            item,
            dict
        ):
            continue

        label = (
            item.get("text")
            or item.get("title")
            or "Source"
        )

        link = item.get(
            "link",
            ""
        )

        if not link:
            continue

        safe_label = html.escape(
            str(label)
        )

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

def render_text_blocks(
    ai_overview
):
    """
    Convert Google AI Overview text blocks into Outlook-friendly
    HTML while preserving the useful formatting.
    """

    text_blocks = ai_overview.get(
        "text_blocks",
        []
    )

    output = []

    for block in text_blocks:

        if not isinstance(
            block,
            dict
        ):
            continue

        block_type = block.get(
            "type",
            ""
        )

        snippet = block.get(
            "snippet",
            ""
        )

        # ----------------------------------------------------
        # PARAGRAPH
        # ----------------------------------------------------

        if block_type == "paragraph":

            if not snippet:
                continue

            paragraph_html = (
                format_google_text(
                    snippet
                )
            )

            paragraph_html = (
                append_snippet_links(
                    paragraph_html,
                    block.get(
                        "snippet_links",
                        []
                    )
                )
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

            list_items = block.get(
                "list",
                []
            )

            rendered_items = []

            for item in list_items:

                if not isinstance(
                    item,
                    dict
                ):
                    continue

                item_snippet = item.get(
                    "snippet",
                    ""
                )

                if not item_snippet:
                    continue

                item_html = (
                    format_google_text(
                        item_snippet
                    )
                )

                item_html = (
                    append_snippet_links(
                        item_html,
                        item.get(
                            "snippet_links",
                            []
                        )
                    )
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

            fallback_html = (
                format_google_text(
                    snippet
                )
            )

            fallback_html = (
                append_snippet_links(
                    fallback_html,
                    block.get(
                        "snippet_links",
                        []
                    )
                )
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

def render_sources(
    ai_overview
):
    """
    Render Google AI Overview references as clickable links.
    """

    references = ai_overview.get(
        "references",
        []
    )

    if not references:
        return ""

    rendered_items = []

    for reference in references:

        if not isinstance(
            reference,
            dict
        ):
            continue

        title = (
            reference.get("title")
            or reference.get("source")
            or "Source"
        )

        source = reference.get(
            "source",
            ""
        )

        link = reference.get(
            "link",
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
                f'style="color:#1a73e8;'
                f'text-decoration:none;">'
                f'{safe_title}</a>'
            )

        else:

            title_html = safe_title

        source_html = ""

        if (
            safe_source
            and safe_source.lower()
            != safe_title.lower()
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

def build_email(
    ai_overview
):
    """
    Build the final Outlook-compatible HTML email.
    """

    narrative = render_text_blocks(
        ai_overview
    )

    if not narrative:

        raise RuntimeError(
            "Google AI Overview was retrieved, but no usable "
            "text could be rendered."
        )

    sources = render_sources(
        ai_overview
    )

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
# GMAIL DELIVERY
# ============================================================

def send_email(body):
    """
    Send the HTML report through Gmail SMTP.
    """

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
    """
    Retrieve, format and send the daily Google AI Overview.
    """

    print(
        "Retrieving Google AI Overview "
        "using fresh-token retries..."
    )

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
        f"Final AI Overview contains "
        f"{len(text_blocks)} text blocks."
    )

    print(
        f"Final AI Overview contains "
        f"{len(references)} references."
    )

    print(
        "Formatting AI Overview..."
    )

    body = build_email(
        ai_overview
    )

    print(
        "Sending report..."
    )

    send_email(
        body
    )

    print(
        "Report sent successfully."
    )


if __name__ == "__main__":
    main()
