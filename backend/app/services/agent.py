"""
Agent Service — LangChain ReAct Agent with MCP Playwright tools.

Architecture:
  User message
      │
      ▼
  LangChain ReAct Agent (GPT-4o)
      │  uses
      ▼
  MCP Playwright (Node.js subprocess via stdio)
      │  browses
      ▼
  sxodim.com / ticketon.kz / kino.kz
      │
      ▼
  Final answer (Russian text)

The MCP server (@playwright/mcp) is launched as a subprocess for each
request and torn down cleanly afterwards. This keeps the design simple
and avoids stale browser state between calls.

Prerequisites (must be installed on the host):
  npm install -g @playwright/mcp
  npx playwright install chromium
"""
import logging
from datetime import date

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_openai import ChatOpenAI
from langgraph.prebuilt import create_react_agent

from app.core.config import settings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# System prompt
# ---------------------------------------------------------------------------

_SYSTEM_PROMPT_TEMPLATE = """\
Ты — дружелюбный AI-ассистент для планирования досуга в Алматы, Казахстан.
Ты помогаешь пользователям находить актуальные мероприятия: концерты, спектакли,
кино, выставки, стендап-шоу и другие события.

Сегодняшняя дата: {current_date}

## Целевые сайты для поиска мероприятий
Используй браузер для посещения этих ресурсов:
- https://sxodim.com/almaty   — концерты, шоу, выставки, театр, стендап
- https://ticketon.kz         — билеты на мероприятия по всему Казахстану
- https://kino.kz             — текущий кинорепертуар в кинотеатрах Алматы

## Правила работы
1. ВСЕГДА проверяй актуальную информацию через браузер — не выдумывай события.
2. Посещай 1–2 наиболее подходящих сайта в зависимости от запроса пользователя.
3. Предлагай 2–3 конкретных варианта с деталями: название, время, место, цена (если есть).
4. Отвечай на том же языке, которым написал пользователь (русский или казахский).
5. Будь кратким, дружелюбным и конкретным — это голосовой ответ, не длинный список.
6. Если мероприятий не нашёл — честно скажи об этом и предложи альтернативу.
"""


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

async def get_agent_response(user_message: str) -> str:
    """
    Run the full agent pipeline for a user query.

    Opens a fresh MCP Playwright connection (headless Chromium subprocess),
    creates a LangGraph ReAct agent with those tools, invokes it, and returns
    the final answer as a string.

    Args:
        user_message: Transcribed user request in Russian / Kazakh / English.

    Returns:
        Agent's final response text.

    Raises:
        Exception: Propagated from LangChain / MCP on unrecoverable errors.
    """
    current_date = date.today().strftime("%d %B %Y")
    system_prompt = _SYSTEM_PROMPT_TEMPLATE.format(current_date=current_date)

    logger.info("Agent starting for message: %r", user_message[:120])

    llm = ChatOpenAI(
        model=settings.llm_model,
        api_key=settings.openai_api_key,
        temperature=settings.llm_temperature,
    )

    # Start MCP Playwright server as a subprocess (headless mode).
    # The `async with` guarantees the Node.js process is cleaned up after the call.
    async with MultiServerMCPClient(
        {
            "playwright": {
                "command": "npx",
                "args": ["@playwright/mcp@latest", "--headless"],
                "transport": "stdio",
            }
        }
    ) as mcp_client:
        tools = mcp_client.get_tools()
        logger.info("MCP tools loaded: %s", [t.name for t in tools])

        agent = create_react_agent(
            model=llm,
            tools=tools,
            prompt=system_prompt,
        )

        result = await agent.ainvoke(
            {
                "messages": [
                    SystemMessage(content=system_prompt),
                    HumanMessage(content=user_message),
                ]
            }
        )

    # The last message in the conversation is the final AI answer
    final_message = result["messages"][-1]
    answer: str = final_message.content

    logger.info("Agent response (%d chars): %r", len(answer), answer[:120])
    return answer
