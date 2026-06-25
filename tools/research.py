#!/usr/bin/env python3
"""Research a topic using Perplexity sonar-pro and return structured findings."""
import os
import sys
import json
import requests
from dotenv import load_dotenv

load_dotenv()


def research(topic: str, depth: str = "comprehensive", recency_days: int = 30) -> dict:
    api_key = os.environ["PERPLEXITY_API_KEY"]

    system_prompt = (
        "You are a research assistant preparing material for a high-quality newsletter. "
        "Given a topic, provide structured research findings as JSON. "
        "Be specific, cite real sources, and surface non-obvious insights."
    )

    user_prompt = f"""Research this topic for a newsletter: {topic}

Return ONLY a valid JSON object with these exact fields:
{{
  "summary": "2-3 sentence overview of the topic and why it matters right now",
  "key_points": [
    {{"point": "concise finding", "detail": "1-2 sentence elaboration"}}
  ],
  "stats_and_data": [
    {{"stat": "specific statistic or data point", "context": "why it matters", "source": "source name or URL"}}
  ],
  "quotes": [
    {{"quote": "notable quote", "attribution": "person/org", "context": "brief context"}}
  ],
  "image_prompts": [
    "specific, cinematic, photorealistic concept for an AI-generated newsletter image"
  ],
  "citations": ["source URL 1", "source URL 2"]
}}

Requirements:
- key_points: 5-7 items
- stats_and_data: 2-4 items (skip if no real data found)
- quotes: 1-3 items (skip if none found)
- image_prompts: exactly 3 items — make them cinematic and specific, not generic
- Focus on information from the last {recency_days} days where possible
- Depth: {depth}"""

    response = requests.post(
        "https://api.perplexity.ai/chat/completions",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": "sonar-pro",
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.2,
        },
        timeout=60,
    )
    response.raise_for_status()

    content = response.json()["choices"][0]["message"]["content"]

    if "```" in content:
        for part in content.split("```"):
            stripped = part.strip().lstrip("json").strip()
            if stripped.startswith("{"):
                content = stripped
                break

    return json.loads(content.strip())


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python research.py '<topic>' [depth] [recency_days]")
        sys.exit(1)

    result = research(
        topic=sys.argv[1],
        depth=sys.argv[2] if len(sys.argv) > 2 else "comprehensive",
        recency_days=int(sys.argv[3]) if len(sys.argv) > 3 else 30,
    )
    print(json.dumps(result, indent=2))
