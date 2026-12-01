import os
import smtplib
import requests
import html
from datetime import datetime
from zoneinfo import ZoneInfo
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText


QUERY = "straits of hormuz situation now"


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
        print("Available Google result keys:")
        print(list(data.keys()))

        raise RuntimeError(
            "Google did not return an AI Overview for this search."
        )

    ai = data["ai_overview"]

    # ---------------------------------------------------------
    # TEMPORARY DIAGNOSTIC OUTPUT
    #
    # This tells us exactly how SerpApi structures the
    # AI Overview returned by Google for this query.
    # ---------------------------------------------------------

    print("\n")
    print("=============================================")
    print("=== AI OVERVIEW STRUCTURE ===")
    print("=============================================")

    print("\nTop-level keys:")
    print(list(ai.keys()))

    for key, value in ai.items():

        print("\n---------------------------------------------")
        print(f"KEY: {key}")
        print(f"TYPE: {type(value).__name__}")

        if isinstance(value, list):

            print(f"ITEM COUNT: {len(value)}")

            for index, item in enumerate(value[:5]):
                print(f"\nITEM {index}:")
                print(repr(item)[:5000])

        elif isinstance(value, dict):

            print("SUBKEYS:")
            print(list(value.keys()))

            print("\nVALUE:")
            print(repr(value)[:5000])

        else:

            print("VALUE:")
            print(repr(value)[:5000])

    print("\n=============================================")
    print("=== END STRUCTURE ===")
    print("=============================================")
    print("\n")

    return ai


def render_item(item):

    if isinstance(item, str):
        return f"<p>{html.escape(item)}</p>"

    if not isinstance(item, dict):
        return ""

    item_type = item.get("type", "")
    text = html.escape(str(item.get("text", "")))

    # Headings
    if item_type in (
        "heading",
        "title",
        "subheading"
    ):
        return f"<h2>{text}</h2>"

    # Normal paragraph
    if item_type == "paragraph":
        return f"<p>{text}</p>"

    # Lists
    if item_type in (
        "list",
        "unordered_list",
        "ordered_list"
    ):

        items = item.get("items", [])
        rendered = []

        for entry in items:

            if isinstance(entry, dict):
                value = entry.get("text", "")
            else:
                value = str(entry)

            rendered.append(
                f"<li>{html.escape(str(value))}</li>"
            )

        return (
            "<ul>"
            + "".join(rendered)
            + "</ul>"
        )

    # Generic text fallback
    if text:
        return f"<p>{text}</p>"

    return ""


def build_email(ai):

    sections = []

    # ---------------------------------------------------------
    # CURRENT PARSER
    #
    # We will modify this after inspecting the actual
    # SerpApi response structure in GitHub Actions.
    # ---------------------------------------------------------

    for key in (
        "text_blocks",
        "contents",
        "blocks"
    ):

        blocks = ai.get(key)

        if blocks:

            print(f"Rendering AI Overview from field: {key}")

            for block in blocks:
                sections.append(
                    render_item(block)
                )

            break

    # Simple text fallback
    if not sections:

        snippet = (
            ai.get("text")
            or ai.get("snippet")
        )

        if snippet:

            print(
                "Rendering AI Overview using "
                "text/snippet fallback."
            )

            sections.append(
                f"<p>{html.escape(str(snippet))}</p>"
            )

        else:

            print(
                "WARNING: AI Overview narrative body "
                "was not found by the current parser."
            )

    # ---------------------------------------------------------
    # SOURCES / REFERENCES
    # ---------------------------------------------------------

    references = ai.get(
        "references",
        []
    )

    if references:

        refs = []

        for ref in references:

            title = html.escape(
                str(
                    ref.get(
                        "title",
                        "Source"
                    )
                )
            )

            link = ref.get(
                "link",
                ""
            )

            if link:

                safe_link = html.escape(
                    link,
                    quote=True
                )

                refs.append(
                    f'<li>'
                    f'<a href="{safe_link}">'
                    f'{title}'
                    f'</a>'
                    f'</li>'
                )

            else:

                refs.append(
                    f"<li>{title}</li>"
                )

        sections.append(
            "<h2>Sources</h2>"
            "<ul>"
            + "".join(refs)
            + "</ul>"
        )

    # ---------------------------------------------------------
    # TIMESTAMP
    # ---------------------------------------------------------

    now = datetime.now(
        ZoneInfo("Asia/Singapore")
    )

    captured = now.strftime(
        "%d %b %Y, %I:%M %p SGT"
    )

    # ---------------------------------------------------------
    # FINAL HTML EMAIL
    # ---------------------------------------------------------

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
            color:#5f6368;
            font-size:13px;
            margin-bottom:24px;
        ">

            Google AI Overview<br>

            Search:
            <b>{html.escape(QUERY)}</b>
            <br>

            Captured:
            {captured}

        </div>

        {''.join(sections)}

        <hr style="
            border:0;
            border-top:
            1px solid #dadce0;
            margin-top:30px;
        ">

        <p style="
            color:#70757a;
            font-size:12px;
        ">

            Automatically retrieved from
            Google Search AI Overview
            using SerpApi.

        </p>

    </div>
    """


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


def main():

    print(
        "Retrieving Google AI Overview..."
    )

    ai = get_ai_overview()

    print(
        "\nFormatting AI Overview..."
    )

    body = build_email(ai)

    print(
        "\nSending report..."
    )

    send_email(body)

    print(
        "\nReport sent successfully."
    )


if __name__ == "__main__":
    main()
