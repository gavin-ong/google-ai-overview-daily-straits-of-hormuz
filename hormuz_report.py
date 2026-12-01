import os
import time
import json
import html
import smtplib
import requests

from datetime import datetime
from zoneinfo import ZoneInfo
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import List, Literal

from google import genai
from google.genai import types
from pydantic import BaseModel, Field


# ============================================================
# CONFIGURATION
# ============================================================

QUERY = (
    "Strait of Hormuz latest developments shipping maritime security "
    "shipping lines freight rates bunker costs war risk insurance "
    "vessel capacity transit times supply chain Singapore"
)

SERPAPI_SEARCH_URL = "https://serpapi.com/search.json"

PREVIOUS_REPORT_FILE = "previous_report.json"

MAX_FRESH_SEARCH_CYCLES = 5

RETRY_WAIT_SECONDS = 10

REQUEST_TIMEOUT_SECONDS = 90

GEMINI_MODEL = "gemini-3.8-flash"


# ============================================================
# MANAGEMENT BRIEFING STRUCTURE
# ============================================================

class DevelopmentItem(BaseModel):
    statement: str = Field(
        description="Concise material development"
    )

    confirmation_status: Literal[
        "CONFIRMED",
        "UNCONFIRMED"
    ]

    change_status: Literal[
        "NEW",
        "WORSENING",
        "IMPROVING",
        "UNCHANGED"
    ]

    source_indexes: List[int] = Field(
        default_factory=list,
        description=(
            "Indexes of supporting sources found in the "
            "current intelligence"
        )
    )


class FreightImpact(BaseModel):
    ocean_freight_rates: str
    bunker_costs: str
    war_risk_and_insurance: str
    vessel_capacity: str
    transit_times: str


class SupplyChainImpact(BaseModel):
    middle_east: str
    asia_europe: str
    singapore: str


class RecommendedAction(BaseModel):
    area: Literal[
        "Customers",
        "Carriers",
        "Routing",
        "Pricing",
        "Operations"
    ]

    action: str

    priority: Literal[
        "HIGH",
        "MEDIUM",
        "LOW"
    ]


class ChangeItem(BaseModel):
    area: str

    change: Literal[
        "NEW",
        "WORSENING",
        "IMPROVING",
        "UNCHANGED"
    ]

    explanation: str


class ManagementBriefing(BaseModel):
    overall_risk: Literal[
        "GREEN",
        "AMBER",
        "RED"
    ]

    risk_explanation: str

    executive_summary: List[str]

    situation: List[DevelopmentItem]

    maritime_security: List[DevelopmentItem]

    shipping_lines: List[DevelopmentItem]

    freight_impact: FreightImpact

    supply_chain_impact: SupplyChainImpact

    recommended_actions: List[
        RecommendedAction
    ]

    changes_since_previous_report: List[
        ChangeItem
    ]

    information_gaps: List[str]


# ============================================================
# RISK CRITERIA
# ============================================================

RISK_CRITERIA = """
GREEN:
Use only when commercial navigation is broadly normal, no
material security restrictions are evident, no significant
carrier rerouting is reported, and no material freight,
bunker, insurance, capacity or transit-time impact is evident.

AMBER:
Use when there are elevated maritime advisories, attacks or
credible threats near commercial routes, selective carrier
rerouting, rising war-risk premiums, freight or bunker
volatility, or moderate capacity and transit-time disruption.

RED:
Use when the Strait is materially shut or inaccessible,
sustained attacks affect commercial vessels, widespread
carrier suspension or rerouting occurs, insurance availability
is withdrawn or severely constrained, or severe cargo and
capacity disruption occurs.

Do not use RED unless the supplied evidence supports at least
one RED condition.
"""


# ============================================================
# HTTP HELPERS
# ============================================================

def request_json(url, params=None):
    """
    Send a GET request and return decoded JSON.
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
    Return True when an AI Overview contains at least one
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
# FRESH SERPAPI GOOGLE SEARCH
# ============================================================

def run_fresh_google_search(
    api_key,
    cycle_number
):
    """
    Run a new Google search with no_cache=true.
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

    if result.get("error"):

        print(
            "SerpApi AI Overview message: "
            + str(result.get("error"))
        )

    return result


# ============================================================
# GOOGLE AI OVERVIEW RETRIEVAL
# ============================================================

def get_ai_overview():
    """
    Retrieve a populated Google AI Overview.

    Every retry uses a completely new Google search and a
    completely new token.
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

        # Complete AI Overview returned directly.
        if has_text_blocks(ai_overview):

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

        # Follow a fresh page token immediately.
        if isinstance(ai_overview, dict):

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

                # Dedicated endpoint returned text_blocks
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

                # Some responses may nest ai_overview.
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
                f"Cycle {cycle}: the fresh Google search did "
                "not return an ai_overview object."
            )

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
# GOOGLE TEXT HELPERS
# ============================================================

def clean_google_markers(text):
    """
    Remove Google highlight markers from plain text.
    """

    if not text:
        return ""

    cleaned = str(text)

    cleaned = cleaned.replace(
        "[Highlight start]",
        ""
    )

    cleaned = cleaned.replace(
        "[Highlight end]",
        ""
    )

    cleaned = cleaned.replace(
        "[Highlight]",
        ""
    )

    return cleaned.strip()


def format_google_text(text):
    """
    Escape unsafe HTML and convert Google highlight markers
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


def append_snippet_links(
    text_html,
    snippet_links
):
    """
    Append hyperlinks supplied with a paragraph or list entry.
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
# BUILD PLAIN-TEXT INTELLIGENCE
# ============================================================

def build_intelligence_text(
    ai_overview
):
    """
    Convert the Google AI Overview into plain text suitable
    for Gemini analysis.
    """

    lines = []

    text_blocks = ai_overview.get(
        "text_blocks",
        []
    )

    for block in text_blocks:

        if not isinstance(block, dict):
            continue

        block_type = block.get(
            "type",
            ""
        )

        snippet = block.get(
            "snippet",
            ""
        )

        if block_type == "heading":

            if snippet:

                lines.append("")
                lines.append(
                    clean_google_markers(
                        snippet
                    ).upper()
                )
                lines.append("")

        elif block_type == "paragraph":

            if snippet:

                lines.append(
                    clean_google_markers(
                        snippet
                    )
                )

                lines.append("")

        elif block_type == "list":

            for item in block.get(
                "list",
                []
            ):

                if not isinstance(item, dict):
                    continue

                item_text = item.get(
                    "snippet",
                    ""
                )

                if item_text:

                    lines.append(
                        "- "
                        + clean_google_markers(
                            item_text
                        )
                    )

            lines.append("")

        elif snippet:

            lines.append(
                clean_google_markers(
                    snippet
                )
            )

            lines.append("")

    references = ai_overview.get(
        "references",
        []
    )

    if references:

        lines.append("")
        lines.append("SOURCES")
        lines.append("")

        for index, reference in enumerate(
            references,
            start=1
        ):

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

            publisher = reference.get(
                "source",
                ""
            )

            link = reference.get(
                "link",
                ""
            )

            lines.append(
                f"[{index}] {title}"
            )

            if publisher:

                lines.append(
                    f"Publisher: {publisher}"
                )

            if link:

                lines.append(
                    f"URL: {link}"
                )

            lines.append("")

    return "\n".join(
        lines
    ).strip()


# ============================================================
# PREVIOUS REPORT
# ============================================================

def empty_previous_report():
    """
    Return the baseline previous-report structure.
    """

    return {
        "report_date": None,
        "captured_at": None,
        "query": None,
        "intelligence_text": None,
        "sources": []
    }


def load_previous_report():
    """
    Load the last successfully delivered source intelligence.
    """

    try:

        with open(
            PREVIOUS_REPORT_FILE,
            "r",
            encoding="utf-8"
        ) as file:

            previous_report = json.load(
                file
            )

    except (
        FileNotFoundError,
        json.JSONDecodeError,
        OSError
    ):

        return empty_previous_report()

    if not isinstance(
        previous_report,
        dict
    ):

        return empty_previous_report()

    return previous_report


def previous_report_to_text(
    previous_report
):
    """
    Convert the previous report into comparison input.
    """

    intelligence_text = (
        previous_report.get(
            "intelligence_text"
        )
    )

    if not intelligence_text:

        return (
            "No previous automated report is available. "
            "Treat the current report as the baseline. "
            "Do not claim that a development is new, worsening "
            "or improving unless the current intelligence "
            "itself explicitly provides that comparison."
        )

    return (
        "Previous report date: "
        + str(
            previous_report.get(
                "report_date"
            )
        )
        + "\nPrevious capture time: "
        + str(
            previous_report.get(
                "captured_at"
            )
        )
        + "\n\n"
        + str(intelligence_text)
    )


# ============================================================
# MANAGEMENT ANALYSIS PROMPT
# ============================================================

def build_management_prompt(
    current_intelligence,
    previous_report_text
):
    """
    Build the evidence-controlled management-analysis prompt.
    """

    return f"""
Prepare a concise Strait of Hormuz management briefing for
PIL Logistics.

Use only CURRENT INTELLIGENCE and PREVIOUS REPORT supplied
below.

Do not use outside knowledge.

Do not invent:
- incidents;
- carrier decisions;
- route changes;
- freight rates;
- bunker movements;
- war-risk premiums;
- insurance restrictions;
- vessel capacity figures;
- transit delays;
- dates;
- source references.

Required analysis:

1. Identify significant current developments.
2. Assess maritime-security implications.
3. Identify confirmed shipping-line operational or routing
   changes.
4. Assess potential impact on:
   - ocean freight rates;
   - bunker costs;
   - war-risk premiums and insurance;
   - vessel capacity;
   - transit times.
5. Assess implications for:
   - Middle East cargo flows;
   - Asia-Europe cargo flows;
   - Singapore-related cargo flows.
6. Assign GREEN, AMBER or RED using the supplied criteria.
7. Recommend proportionate, practical actions for PIL
   Logistics covering:
   - customers;
   - carriers;
   - routing;
   - pricing;
   - operations.
8. Compare CURRENT INTELLIGENCE with PREVIOUS REPORT.

Rules:

- Mark each material development CONFIRMED or UNCONFIRMED.
- Classify each change as NEW, WORSENING, IMPROVING or
  UNCHANGED.
- Use only source indexes found in CURRENT INTELLIGENCE.
- Separate reported facts from possible operational impact.
- If an area is not supported by evidence, write:
  "No confirmed material change identified."
- Do not convert a possible impact into a confirmed fact.
- Do not state that PIL Logistics has taken an action.
- Recommendations are considerations, not company decisions.
- Keep the executive summary to no more than five bullets.
- Keep the briefing concise.
- If PREVIOUS REPORT is a baseline placeholder, state that
  no previous automated report is available for comparison.

RISK CRITERIA:

{RISK_CRITERIA}

CURRENT INTELLIGENCE:

{current_intelligence}

PREVIOUS REPORT:

{previous_report_text}
"""


# ============================================================
# GEMINI MANAGEMENT ANALYSIS
# ============================================================

def generate_management_briefing(
    current_intelligence,
    previous_report
):
    """
    Generate the structured management briefing through Gemini.
    """

    api_key = os.environ[
        "GEMINI_API_KEY"
    ]

    client = genai.Client(
        api_key=api_key
    )

    previous_report_text = (
        previous_report_to_text(
            previous_report
        )
    )

    prompt = build_management_prompt(
        current_intelligence,
        previous_report_text
    )

    print(
        "Generating structured management briefing..."
    )

    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=ManagementBriefing,
            temperature=0.1
        )
    )

    if not response.text:

        raise RuntimeError(
            "Gemini returned an empty management briefing."
        )

    try:

        briefing = (
            ManagementBriefing.model_validate_json(
                response.text
            )
        )

    except Exception as error:

        print(
            "Gemini response could not be validated:"
        )

        print(
            response.text[:5000]
        )

        raise RuntimeError(
            "Gemini returned an invalid management-briefing "
            "structure."
        ) from error

    print(
        "Management briefing generated successfully."
    )

    return briefing


# ============================================================
# RENDER RAW GOOGLE AI OVERVIEW
# ============================================================

def render_text_blocks(
    ai_overview
):
    """
    Convert Google AI Overview text blocks into HTML.
    """

    text_blocks = ai_overview.get(
        "text_blocks",
        []
    )

    output = []

    for block in text_blocks:

        if not isinstance(block, dict):
            continue

        block_type = block.get(
            "type",
            ""
        )

        snippet = block.get(
            "snippet",
            ""
        )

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

        elif block_type == "list":

            rendered_items = []

            for item in block.get(
                "list",
                []
            ):

                if not isinstance(item, dict):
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


def render_sources(
    ai_overview
):
    """
    Render Google AI Overview references.
    """

    references = ai_overview.get(
        "references",
        []
    )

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
        '<ol style="'
        'margin:0 0 20px 20px;'
        'padding-left:15px;">'
        + "".join(rendered_items)
        + '</ol>'
    )


def build_source_intelligence_html(
    ai_overview,
    captured
):
    """
    Build the underlying Google AI Overview section.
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

    return f"""
    <div style="
        font-family:Arial,Helvetica,sans-serif;
        max-width:820px;
        color:#202124;
        line-height:1.6;
        font-size:15px;
    ">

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

    </div>
    """


# ============================================================
# RENDER MANAGEMENT BRIEFING
# ============================================================

def risk_color(risk):
    """
    Return an Outlook-compatible risk colour.
    """

    colors = {
        "GREEN": "#137333",
        "AMBER": "#b06000",
        "RED": "#b3261e"
    }

    return colors.get(
        risk,
        "#5f6368"
    )


def render_development_items(items):
    """
    Render structured development items.
    """

    if not items:

        return (
            "<p>No confirmed material change identified.</p>"
        )

    rendered = []

    for item in items:

        sources = ""

        if item.source_indexes:

            source_text = ", ".join(
                f"[{index}]"
                for index in item.source_indexes
            )

            sources = (
                '<div style="'
                'font-size:12px;'
                'color:#70757a;'
                'margin-top:4px;">'
                f'Sources: {source_text}'
                '</div>'
            )

        rendered.append(
            '<li style="margin-bottom:12px;">'
            f'<strong>'
            f'{html.escape(item.change_status)}'
            f'</strong>'
            f' · '
            f'{html.escape(item.confirmation_status)}'
            f'<br>'
            f'{html.escape(item.statement)}'
            f'{sources}'
            '</li>'
        )

    return (
        '<ul style="padding-left:22px;">'
        + "".join(rendered)
        + "</ul>"
    )


def render_management_briefing(
    briefing,
    captured
):
    """
    Convert the structured briefing into Outlook HTML.
    """

    risk = briefing.overall_risk

    executive_summary = "".join(
        '<li style="margin-bottom:8px;">'
        f'{html.escape(item)}'
        '</li>'
        for item in briefing.executive_summary
    )

    recommendations = "".join(
        '<li style="margin-bottom:10px;">'
        f'<strong>{html.escape(item.priority)}</strong>'
        f' · {html.escape(item.area)}'
        f'<br>{html.escape(item.action)}'
        '</li>'
        for item in briefing.recommended_actions
    )

    changes = "".join(
        '<li style="margin-bottom:10px;">'
        f'<strong>{html.escape(item.change)}</strong>'
        f' · {html.escape(item.area)}'
        f'<br>{html.escape(item.explanation)}'
        '</li>'
        for item in briefing.changes_since_previous_report
    )

    if briefing.information_gaps:

        information_gaps = "".join(
            f'<li style="margin-bottom:8px;">'
            f'{html.escape(item)}</li>'
            for item in briefing.information_gaps
        )

    else:

        information_gaps = (
            "<li>No material information gaps identified "
            "within the supplied intelligence.</li>"
        )

    return f"""
    <div style="
        font-family:Arial,Helvetica,sans-serif;
        max-width:820px;
        color:#202124;
        line-height:1.55;
        font-size:15px;
    ">

        <h1 style="
            font-size:24px;
            margin-bottom:8px;
        ">
            Strait of Hormuz Management Briefing
        </h1>

        <div style="
            background:#fff8e1;
            border:1px solid #f9ab00;
            padding:10px 12px;
            margin:12px 0 20px 0;
            font-size:12px;
            color:#5f4600;
        ">
            AI-generated management analysis based on the
            public-source Google AI Overview below. Validate
            material operational decisions against carrier
            notices and official maritime advisories.
        </div>

        <div style="
            border-left:6px solid {risk_color(risk)};
            background:#f8f9fa;
            padding:14px 16px;
            margin-bottom:24px;
        ">

            <div style="
                font-size:20px;
                font-weight:700;
                color:{risk_color(risk)};
            ">
                Overall Risk:
                {html.escape(risk)}
            </div>

            <div style="
                margin-top:6px;
            ">
                {html.escape(
                    briefing.risk_explanation
                )}
            </div>

            <div style="
                color:#5f6368;
                font-size:12px;
                margin-top:8px;
            ">
                Generated:
                {captured}
            </div>

        </div>

        <h2>Executive Summary</h2>
        <ul>{executive_summary}</ul>

        <h2>Situation</h2>
        {render_development_items(
            briefing.situation
        )}

        <h2>Maritime Security</h2>
        {render_development_items(
            briefing.maritime_security
        )}

        <h2>Shipping Lines</h2>
        {render_development_items(
            briefing.shipping_lines
        )}

        <h2>Freight Impact</h2>

        <ul>
            <li>
                <strong>Ocean freight rates:</strong>
                {html.escape(
                    briefing.freight_impact
                    .ocean_freight_rates
                )}
            </li>

            <li>
                <strong>Bunker costs:</strong>
                {html.escape(
                    briefing.freight_impact
                    .bunker_costs
                )}
            </li>

            <li>
                <strong>War risk and insurance:</strong>
                {html.escape(
                    briefing.freight_impact
                    .war_risk_and_insurance
                )}
            </li>

            <li>
                <strong>Vessel capacity:</strong>
                {html.escape(
                    briefing.freight_impact
                    .vessel_capacity
                )}
            </li>

            <li>
                <strong>Transit times:</strong>
                {html.escape(
                    briefing.freight_impact
                    .transit_times
                )}
            </li>
        </ul>

        <h2>Supply-Chain Impact</h2>

        <ul>
            <li>
                <strong>Middle East:</strong>
                {html.escape(
                    briefing.supply_chain_impact
                    .middle_east
                )}
            </li>

            <li>
                <strong>Asia-Europe:</strong>
                {html.escape(
                    briefing.supply_chain_impact
                    .asia_europe
                )}
            </li>

            <li>
                <strong>Singapore:</strong>
                {html.escape(
                    briefing.supply_chain_impact
                    .singapore
                )}
            </li>
        </ul>

        <h2>Recommended Actions for PIL Logistics</h2>
        <ul>{recommendations}</ul>

        <h2>Changes Since Previous Report</h2>
        <ul>{changes}</ul>

        <h2>Information Gaps</h2>
        <ul>{information_gaps}</ul>

    </div>
    """


# ============================================================
# SAVE CURRENT INTELLIGENCE
# ============================================================

def build_sources_for_storage(
    ai_overview
):
    """
    Build source metadata for previous_report.json.
    """

    sources = []

    for index, reference in enumerate(
        ai_overview.get(
            "references",
            []
        ),
        start=1
    ):

        if not isinstance(reference, dict):
            continue

        sources.append({
            "index": index,
            "title": reference.get(
                "title",
                ""
            ),
            "source": reference.get(
                "source",
                ""
            ),
            "link": reference.get(
                "link",
                ""
            )
        })

    return sources


def save_current_report(
    current_intelligence,
    ai_overview,
    now
):
    """
    Save today's source intelligence for tomorrow.
    """

    report = {
        "report_date": now.strftime(
            "%Y-%m-%d"
        ),
        "captured_at": now.isoformat(),
        "query": QUERY,
        "intelligence_text":
            current_intelligence,
        "sources":
            build_sources_for_storage(
                ai_overview
            )
    }

    with open(
        PREVIOUS_REPORT_FILE,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            report,
            file,
            ensure_ascii=False,
            indent=2
        )

    print(
        "Current source intelligence saved for "
        "the next comparison."
    )


# ============================================================
# GMAIL DELIVERY
# ============================================================

def send_email(body):
    """
    Send the final HTML briefing through Gmail SMTP.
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
        "Strait of Hormuz Management Briefing | "
        + date_text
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
# MAIN PROCESS
# ============================================================

def main():
    """
    Retrieve, analyse, email and save the daily report.
    """

    print(
        "Retrieving Google AI Overview "
        "using fresh-token retries..."
    )

    ai_overview = get_ai_overview()

    current_intelligence = (
        build_intelligence_text(
            ai_overview
        )
    )

    if not current_intelligence:

        raise RuntimeError(
            "No current intelligence could be extracted."
        )

    print(
        "Loading previous report..."
    )

    previous_report = (
        load_previous_report()
    )

    briefing = (
        generate_management_briefing(
            current_intelligence,
            previous_report
        )
    )

    now = datetime.now(
        ZoneInfo("Asia/Singapore")
    )

    captured = now.strftime(
        "%d %b %Y, %I:%M %p SGT"
    )

    print(
        "Formatting management briefing..."
    )

    management_html = (
        render_management_briefing(
            briefing,
            captured
        )
    )

    print(
        "Formatting underlying Google AI Overview..."
    )

    source_intelligence_html = (
        build_source_intelligence_html(
            ai_overview,
            captured
        )
    )

    final_email_body = (
        management_html
        + '<hr style="'
        + 'border:0;'
        + 'border-top:2px solid #dadce0;'
        + 'margin:36px 0;">'
        + '<div style="'
        + 'font-family:Arial,Helvetica,sans-serif;'
        + 'max-width:820px;">'
        + '<h1 style="'
        + 'font-size:22px;'
        + 'color:#202124;">'
        + 'Underlying Google AI Overview'
        + '</h1>'
        + '</div>'
        + source_intelligence_html
    )

    print(
        "Sending report..."
    )

    send_email(
        final_email_body
    )

    print(
        "Email sent successfully."
    )

    # Save only after successful email delivery.
    save_current_report(
        current_intelligence,
        ai_overview,
        now
    )

    print(
        "Report process completed successfully."
    )


if __name__ == "__main__":
    main()
