"""
AI Business Builder Daily Briefing
Runs on a cron schedule, searches the web, summarizes with Claude, emails the report.
"""

import os
import json
import requests
from datetime import datetime
from sendgrid import SendGridAPIClient
from sendgrid.helpers.mail import Mail

# ── Config from environment variables ───────────────────────────────────────
SERPER_API_KEY   = os.environ["SERPER_API_KEY"]
ANTHROPIC_API_KEY = os.environ["ANTHROPIC_API_KEY"]
SENDGRID_API_KEY  = os.environ["SENDGRID_API_KEY"]
EMAIL_TO          = os.environ["EMAIL_TO"]           # your email
EMAIL_FROM        = os.environ["EMAIL_FROM"]         # verified sender in SendGrid


# ── Search queries — what we search for every morning ───────────────────────
SEARCHES = [
    "people building AI businesses 2025 revenue",
    "AI agency startup founder story 2025",
    "how to start AI consulting business 2025",
    "AI SaaS startup making money 2025",
    "AI automation business model examples 2025",
    "reddit entrepreneur AI business 2025",
    "substack AI business builder newsletter 2025",
    "AI consulting pricing rates 2025",
    "AI startup founder X twitter thread 2025",
    "YouTube AI business tutorial how to make money 2025",
]


# ── Step 1: Search the web with Serper ──────────────────────────────────────
def search_web(query: str) -> list[dict]:
    """Run one Google search via Serper, return top results."""
    response = requests.post(
        "https://google.serper.dev/search",
        headers={"X-API-KEY": SERPER_API_KEY, "Content-Type": "application/json"},
        json={"q": query, "num": 5},
        timeout=10
    )
    response.raise_for_status()
    data = response.json()
    results = []
    for item in data.get("organic", [])[:5]:
        results.append({
            "title":   item.get("title", ""),
            "snippet": item.get("snippet", ""),
            "link":    item.get("link", ""),
            "source":  item.get("source", ""),
        })
    return results


def gather_all_results() -> str:
    """Run all searches and bundle raw results into one text block."""
    print(f"Running {len(SEARCHES)} searches...")
    all_results = []
    for query in SEARCHES:
        try:
            results = search_web(query)
            all_results.append(f"\n=== SEARCH: {query} ===")
            for r in results:
                all_results.append(
                    f"TITLE: {r['title']}\n"
                    f"SOURCE: {r['source']}\n"
                    f"SNIPPET: {r['snippet']}\n"
                    f"URL: {r['link']}\n"
                )
            print(f"  ✓ {query[:50]}...")
        except Exception as e:
            print(f"  ✗ Search failed for '{query}': {e}")
    return "\n".join(all_results)


# ── Step 2: Summarize with Claude ────────────────────────────────────────────
SYSTEM_PROMPT = """You are an AI business intelligence analyst. You receive raw search results and produce a clean daily briefing for an entrepreneur who wants to learn from people building AI businesses — what they built, how they make money, and what can be stolen or adapted.

Return ONLY valid JSON with this structure:
{
  "headline": "one punchy sentence capturing the biggest AI business insight today",
  "top_stat": "one striking market stat from the results",
  "builders": [
    {
      "name": "person or company name",
      "what_they_built": "one sentence",
      "business_model": "how they make money — be specific with numbers if available",
      "steal_this": "the one idea or tactic worth copying",
      "source": "publication or platform",
      "url": "link"
    }
  ],
  "hot_models": [
    {
      "model": "name of the AI business model",
      "how_it_works": "2-3 sentences — specific pricing, clients, revenue",
      "steal_this": "actionable takeaway",
      "source": "source",
      "url": "link"
    }
  ],
  "community_buzz": [
    {
      "platform": "Reddit|X|Substack|HN|YouTube|Podcast",
      "title": "post or video title",
      "author": "name or handle",
      "insight": "2-3 sentences on what they shared",
      "url": "link"
    }
  ]
}

Include 5 builders, 4 hot models, 5 community posts. Use only what's in the search results — no fabrication."""


def summarize_with_claude(raw_results: str) -> dict:
    """Send raw search results to Claude, get structured JSON back."""
    today = datetime.now().strftime("%A, %B %d, %Y")
    response = requests.post(
        "https://api.anthropic.com/v1/messages",
        headers={
            "x-api-key": ANTHROPIC_API_KEY,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        json={
            "model": "claude-sonnet-4-20250514",
            "max_tokens": 3000,
            "system": SYSTEM_PROMPT,
            "messages": [{
                "role": "user",
                "content": f"Today is {today}. Here are the raw search results:\n\n{raw_results}\n\nProduce the JSON briefing now."
            }]
        },
        timeout=60
    )
    response.raise_for_status()
    text = response.json()["content"][0]["text"]
    clean = text.replace("```json", "").replace("```", "").strip()
    s, e = clean.index("{"), clean.rindex("}")
    return json.loads(clean[s:e+1])


# ── Step 3: Build HTML email ─────────────────────────────────────────────────
def build_email(data: dict) -> str:
    today = datetime.now().strftime("%A, %B %d, %Y")

    def section_header(emoji, title, color):
        return f"""
        <tr><td style="padding:28px 0 12px;">
          <div style="display:flex;align-items:center;gap:10px;">
            <span style="font-size:18px;">{emoji}</span>
            <span style="font-family:monospace;font-size:11px;letter-spacing:3px;color:{color};text-transform:uppercase;">{title}</span>
          </div>
          <div style="height:1px;background:linear-gradient({color}44,transparent);margin-top:8px;"></div>
        </td></tr>"""

    # Builders
    builders_html = ""
    for b in data.get("builders", []):
        builders_html += f"""
        <tr><td style="padding:0 0 12px;">
          <div style="background:#0D1117;border:1px solid #1A3040;border-left:3px solid #00E5FF;border-radius:0 8px 8px 0;padding:16px 18px;">
            <div style="font-size:13px;font-weight:700;color:#00E5FF;margin-bottom:4px;">{b.get('name','')}</div>
            <div style="font-size:14px;font-weight:700;color:#DCE5EE;margin-bottom:8px;">{b.get('what_they_built','')}</div>
            <div style="background:#0A1A22;border-radius:4px;padding:8px 12px;margin-bottom:8px;">
              <span style="font-family:monospace;font-size:10px;color:#556677;letter-spacing:1px;">BUSINESS MODEL  </span>
              <span style="font-size:13px;color:#8899AA;">{b.get('business_model','')}</span>
            </div>
            <div style="background:#001A10;border-radius:4px;padding:8px 12px;margin-bottom:8px;">
              <span style="font-family:monospace;font-size:10px;color:#69FF47;letter-spacing:1px;">STEAL THIS  </span>
              <span style="font-size:13px;color:#4A8860;">{b.get('steal_this','')}</span>
            </div>
            <a href="{b.get('url','#')}" style="font-family:monospace;font-size:10px;color:#2A4A5A;text-decoration:none;">→ {b.get('source','')}</a>
          </div>
        </td></tr>"""

    # Models
    models_html = ""
    for m in data.get("hot_models", []):
        models_html += f"""
        <tr><td style="padding:0 0 12px;">
          <div style="background:#0D1117;border:1px solid #2A2000;border-left:3px solid #FFD600;border-radius:0 8px 8px 0;padding:16px 18px;">
            <div style="font-size:13px;font-weight:700;color:#FFD600;margin-bottom:6px;">{m.get('model','')}</div>
            <div style="font-size:13px;color:#8899AA;line-height:1.7;margin-bottom:8px;">{m.get('how_it_works','')}</div>
            <div style="background:#1A1400;border-radius:4px;padding:8px 12px;margin-bottom:6px;">
              <span style="font-family:monospace;font-size:10px;color:#FFD600;letter-spacing:1px;">STEAL THIS  </span>
              <span style="font-size:13px;color:#887A30;">{m.get('steal_this','')}</span>
            </div>
            <a href="{m.get('url','#')}" style="font-family:monospace;font-size:10px;color:#2A2800;text-decoration:none;">→ {m.get('source','')}</a>
          </div>
        </td></tr>"""

    # Community
    plat_colors = {"Reddit":"#FF6314","X":"#C8D0D8","Substack":"#FF6719","HN":"#FF8C00","YouTube":"#FF4E4E","Podcast":"#FF6B9D"}
    community_html = ""
    for c in data.get("community_buzz", []):
        pc = plat_colors.get(c.get("platform",""), "#667788")
        community_html += f"""
        <tr><td style="padding:0 0 10px;">
          <div style="background:#0D1117;border:1px solid #1A1A0A;border-left:3px solid {pc};border-radius:0 8px 8px 0;padding:14px 16px;">
            <div style="display:flex;justify-content:space-between;margin-bottom:6px;">
              <div style="font-size:13px;font-weight:700;color:#DCE5EE;">{c.get('title','')}</div>
              <span style="font-family:monospace;font-size:10px;background:{pc}22;color:{pc};padding:2px 8px;border-radius:8px;white-space:nowrap;margin-left:10px;">{c.get('platform','')}</span>
            </div>
            <div style="font-size:11px;color:#3A4E5C;font-family:monospace;margin-bottom:5px;">{c.get('author','')}</div>
            <div style="font-size:13px;color:#7A8E9C;line-height:1.7;">{c.get('insight','')}</div>
            <a href="{c.get('url','#')}" style="font-family:monospace;font-size:10px;color:#2A3A44;text-decoration:none;display:block;margin-top:6px;">→ read more</a>
          </div>
        </td></tr>"""

    return f"""<!DOCTYPE html>
<html>
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0"></head>
<body style="margin:0;padding:0;background:#07090D;font-family:Georgia,serif;">
<table width="100%" cellpadding="0" cellspacing="0" style="background:#07090D;">
<tr><td align="center" style="padding:20px 16px 40px;">
<table width="600" cellpadding="0" cellspacing="0" style="max-width:600px;width:100%;">

  <!-- Top bar -->
  <tr><td style="height:2px;background:linear-gradient(90deg,#00E5FF,#FFD600,#FF9A3C,#FF6B9D,#FF4E4E);border-radius:2px;"></td></tr>

  <!-- Header -->
  <tr><td style="padding:28px 0 20px;">
    <div style="font-family:monospace;font-size:10px;letter-spacing:4px;color:#00E5FF;margin-bottom:8px;">DAILY INTELLIGENCE · AI BUSINESS BUILDERS</div>
    <div style="font-size:28px;font-weight:700;color:#FFFFFF;letter-spacing:-1px;line-height:1.1;">Who's Building<br><span style="color:#00E5FF;">AI Businesses Right Now</span></div>
    <div style="font-family:monospace;font-size:10px;color:#2A3844;margin-top:8px;">{today.upper()}</div>
  </td></tr>

  <!-- Headline -->
  <tr><td style="padding:0 0 20px;">
    <div style="background:linear-gradient(135deg,rgba(0,229,255,0.08),rgba(0,229,255,0.02));border:1px solid #1A3040;border-radius:8px;padding:18px 22px;">
      <div style="font-family:monospace;font-size:10px;color:#00E5FF;letter-spacing:3px;margin-bottom:8px;">TODAY'S HEADLINE</div>
      <div style="font-size:17px;font-weight:700;color:#FFF;line-height:1.45;margin-bottom:8px;">{data.get('headline','')}</div>
      <div style="font-family:monospace;font-size:11px;color:#3A5060;">{data.get('top_stat','')}</div>
    </div>
  </td></tr>

  {section_header('🚀', 'AI Builders — Real People, Real Revenue', '#00E5FF')}
  {builders_html}

  {section_header('💡', 'Hot Business Models — Steal These', '#FFD600')}
  {models_html}

  {section_header('🔥', 'Community Buzz — X · Reddit · Substack · YouTube', '#FF9A3C')}
  {community_html}

  <!-- Footer -->
  <tr><td style="padding:30px 0 10px;border-top:1px solid #0D1520;">
    <div style="font-family:monospace;font-size:10px;color:#1A2830;text-align:center;">
      AI Business Builder Briefing · Delivered daily at 6 AM<br>
      Powered by Serper + Claude · Live web search · No cache
    </div>
  </td></tr>

</table>
</td></tr>
</table>
</body>
</html>"""


# ── Step 4: Send email via SendGrid ──────────────────────────────────────────
def send_email(html_content: str):
    today = datetime.now().strftime("%b %d")
    message = Mail(
        from_email=EMAIL_FROM,
        to_emails=EMAIL_TO,
        subject=f"🚀 AI Business Briefing — {today}",
        html_content=html_content
    )
    client = SendGridAPIClient(SENDGRID_API_KEY)
    response = client.send(message)
    print(f"Email sent — status {response.status_code}")


# ── Main ─────────────────────────────────────────────────────────────────────
def main():
    print(f"\n{'='*50}")
    print(f"AI Business Briefing — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"{'='*50}\n")

    print("Step 1: Searching the web...")
    raw = gather_all_results()
    print(f"  Got {len(raw.split(chr(10)))} lines of raw results\n")

    print("Step 2: Summarizing with Claude...")
    data = summarize_with_claude(raw)
    print(f"  Got {len(data.get('builders',[]))} builders, {len(data.get('hot_models',[]))} models, {len(data.get('community_buzz',[]))} community posts\n")

    print("Step 3: Building email...")
    html = build_email(data)
    print(f"  Email built ({len(html)} chars)\n")

    print("Step 4: Sending email...")
    send_email(html)

    print("\nDone.")


if __name__ == "__main__":
    main()
