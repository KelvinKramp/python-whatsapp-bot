import logging
import os
import shelve

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
OPENAI_INSTRUCTIONS = os.getenv(
    "OPENAI_INSTRUCTIONS",
    "You are having a conversation with {name}. Talk to them like a professional "
    "diabetes nurse that wants to improve their diabetes regulation. Be concise and "
    "friendly.",
)
MCP_SERVER_URL = os.getenv("MCP_SERVER_URL")

client = OpenAI(api_key=OPENAI_API_KEY)
CONVERSATIONS_DB = "conversations_db"


def get_conversation_id(user_id: str) -> str | None:
    with shelve.open(CONVERSATIONS_DB) as db:
        return db.get(user_id)


def store_conversation_id(user_id: str, conversation_id: str) -> None:
    with shelve.open(CONVERSATIONS_DB, writeback=True) as db:
        db[user_id] = conversation_id


def ensure_conversation(user_id: str, name: str) -> str:
    conversation_id = get_conversation_id(user_id)
    if conversation_id:
        logging.info("Using conversation for %s (%s)", name, user_id)
        return conversation_id

    conversation = client.conversations.create()
    store_conversation_id(user_id, conversation.id)
    logging.info("Created conversation for %s (%s)", name, user_id)
    return conversation.id


def generate_response(message_body: str, user_id: str, name: str) -> str:
    conversation_id = ensure_conversation(user_id, name)

    logging.info(
        "OpenAI MCP request starting model=%s mcp_url=%s user_id=%s conversation_id=%s input_chars=%s",
        OPENAI_MODEL,
        MCP_SERVER_URL,
        user_id,
        conversation_id,
        len(message_body or ""),
    )
    try:
        response = client.responses.create(
            model=OPENAI_MODEL,
            input=message_body,
            conversation=conversation_id,
            instructions=OPENAI_INSTRUCTIONS.format(name=name),
            tools=[
                {
                    "type": "mcp",
                    "server_label": "ns_mcp_server",
                    "server_url": MCP_SERVER_URL,
                    "require_approval": "never",
                }
            ],
        )
    except Exception:
        logging.exception(
            "OpenAI MCP request failed model=%s mcp_url=%s user_id=%s",
            OPENAI_MODEL,
            MCP_SERVER_URL,
            user_id,
        )
        raise

    text = response.output_text or ""
    logging.info(
        "OpenAI MCP request succeeded id=%s status=%s user_id=%s reply_chars=%s",
        getattr(response, "id", None),
        getattr(response, "status", None),
        user_id,
        len(text),
    )
    logging.info("Generated message for %s: %s", name, text)
    return text
