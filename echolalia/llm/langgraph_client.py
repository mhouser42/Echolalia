import logging
import asyncio
import os
from typing import Dict, Optional, Any, List
import json
import random
import re

from langchain_core.messages import SystemMessage, HumanMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import START, MessagesState, StateGraph
from echolalia.utils.fears import expand_fears

logger = logging.getLogger('LangGraphClient')


class LangGraphClient:
    """
    Handle LangGraph memory and conversation history functionality.
    Uses environment variables for authentication and maintains user summaries, doppelgangers, and chat history.
    """

    def __init__(self, langgraph_token: Optional[str] = None):
        """
        Initialize the LangGraphClient for memory and conversation tracking.

        Args:
            langgraph_token: Optional API token for LangGraph
        """
        self.langgraph_token = langgraph_token or os.getenv('LANGGRAPH')
        if not self.langgraph_token:
            raise ValueError("LANGGRAPH environment variable is required for authentication.")

        self.memory = MemorySaver()
        self.workflow = self._setup_workflow()
        self.user_threads: Dict[str, str] = {}
        self.user_summaries: Dict[str, str] = {}
        self.doppelgangers: Dict[str, Dict[str, Any]] = {}
        self.chat_history: Dict[str, List[Dict[str, Any]]] = {}

        logger.info("LangGraphClient initialized with LangGraph memory")

    def _setup_workflow(self):
        """
        Set up the LangGraph workflow for memory handling.

        Returns:
            Compiled workflow
        """
        workflow = StateGraph(state_schema=MessagesState)
        logger.info("Setting up LangGraph workflow")

        async def call_api(state: MessagesState):
            messages = state.get("messages", [])
            formatted_messages = []
            for msg in messages:
                if isinstance(msg, dict):
                    formatted_messages.append(msg)
                elif hasattr(msg, 'content'):
                    role = "system" if isinstance(msg, SystemMessage) else "user"
                    if hasattr(msg, 'additional_kwargs') and 'function_call' in msg.additional_kwargs:
                        role = "function"
                    formatted_messages.append({
                        "role": role,
                        "content": msg.content
                    })
                else:
                    formatted_messages.append({
                        "role": "user",
                        "content": str(msg)
                    })

            return {"messages": formatted_messages}

        workflow.add_node("model", call_api)
        workflow.add_edge(START, "model")
        logger.info('LangGraph workflow compiled')
        return workflow.compile(checkpointer=self.memory)

    async def store_message(self, channel_id: str, user_id: str, message: str, username: str):
        """
        Store a user message in the chat history.

        Args:
            channel_id: The channel ID where the message was sent
            user_id: The user ID of the message author
            message: The message content
            username: The display name of the user
        """
        if channel_id not in self.chat_history:
            self.chat_history[channel_id] = []

        self.chat_history[channel_id].append({
            "user_id": user_id,
            "username": username,
            "message": message,
            "timestamp": asyncio.get_event_loop().time()
        })

        if len(self.chat_history[channel_id]) > 100:
            self.chat_history[channel_id] = self.chat_history[channel_id][-100:]

    async def get_chat_history(self, channel_id: str, limit: int = 20) -> List[Dict[str, Any]]:
        """
        Get recent chat history for a channel.

        Args:
            channel_id: The channel ID to get history for
            limit: Maximum number of messages to return

        Returns:
            List of recent messages
        """
        if channel_id not in self.chat_history:
            return []

        return self.chat_history[channel_id][-limit:]

    async def get_user_history(self, channel_id: str, user_id: str, limit: int = 20) -> List[Dict[str, Any]]:
        """
        Get recent chat history for a specific user in a channel.

        Args:
            channel_id: The channel ID to get history from
            user_id: The user ID to filter messages for
            limit: Maximum number of messages to return

        Returns:
            List of recent messages from the user
        """
        if channel_id not in self.chat_history:
            return []

        user_messages = [msg for msg in self.chat_history[channel_id] if msg["user_id"] == user_id]
        return user_messages[-limit:]

    async def summarize_user(self, llm_client, user_id: str, user_data: Dict[str, Any]) -> str:
        """
        Generate a summary of a user based on their messages and profile.

        Args:
            llm_client: The LLM client to use for generation
            user_id: The user ID to summarize
            user_data: The user's profile data

        Returns:
            A summary of the user's communication style and personality
        """
        all_user_messages = []
        for channel_id, messages in self.chat_history.items():
            user_messages = [msg["message"] for msg in messages if msg["user_id"] == user_id]
            all_user_messages.extend(user_messages)

        recent_messages = all_user_messages[-50:] if len(all_user_messages) > 50 else all_user_messages

        prompt = f"""
        Generate a concise summary of this user's communication style, personality traits, and typical topics of interest based on their profile and messages.

        USER PROFILE:
        - Name: {user_data.get('names', ['Unknown'])[0]}
        - Bio: {user_data.get('bio', 'No bio provided')}
        - Fears: {', '.join(user_data.get('fears', ['None']))}

        RECENT MESSAGES:
        {chr(10).join(recent_messages)}

        Key points to include in summary:
        1. Communication style and tone
        2. Recurring topics or themes
        3. Personality traits and interests
        4. Specific fears or anxieties
        5. Important relationships with other users
        6. Stylistic elements of their language
        7. Word choices and vocabulary patterns
        8. IGNORE ALL PROPER NAMES in messages - use generic descriptions instead

        SUMMARY:
        """

        try:
            summary = await llm_client.generate_custom_response(prompt)
            if not summary or len(summary.strip()) == 0:
                summary = "No significant communication patterns detected."
            else:
                summary = summary.strip()
        except Exception as e:
            logger.error(f"Failed to generate user summary: {e}")
            summary = "Unable to generate summary at this time."

        self.user_summaries[user_id] = summary
        return summary

    async def create_doppelganger(self, llm_client, user_id: str, user_data: Dict[str, Any], summary: str):
        expanded_fears = expand_fears(user_data.get('fears', []))

        ligotti_reference = ""
        used_paragraph_ids = []

        if hasattr(llm_client, 'mongo_db') and llm_client.mongo_db:
            try:
                if "used_paragraphs" not in self.doppelgangers.get(user_id, {}):
                    used_paragraphs = []
                else:
                    used_paragraphs = self.doppelgangers[user_id]["used_paragraphs"]

                matching_paragraphs = await llm_client.mongo_db.db["ligotti_paragraphs"].find(
                    {
                        "_id": {"$nin": used_paragraphs},
                        "$or": [
                            {"fears": {"$in": expanded_fears}},
                            {"primary_entity": {"$in": expanded_fears}},
                        ],
                    }
                ).limit(4).to_list(length=4)

                if len(matching_paragraphs) < 3:
                    random_paragraphs = await llm_client.mongo_db.db["ligotti_paragraphs"].aggregate([
                        {"$match": {"_id": {"$nin": used_paragraphs}}},
                        {"$sample": {"size": 3 - len(matching_paragraphs)}}
                    ]).to_list(length=3)
                    matching_paragraphs.extend(random_paragraphs)

                valid_paragraphs = []
                for p in matching_paragraphs:
                    title = p.get("primary_entity") or "Untitled"
                    content = p.get("content") or p.get("summary") or ""
                    if not content:
                        continue
                    valid_paragraphs.append(
                        {
                            "_id": p["_id"],
                            "title": title,
                            "content": content,
                        }
                    )

                if valid_paragraphs:
                    ligotti_references = "\n\n".join(
                        [f"FROM '{p['title']}': {p['content']}" for p in valid_paragraphs]
                    )

                    ligotti_reference = (
                        "\n\nLIGOTTI INSPIRATION (draw from these thematically):\n\n"
                        f"{ligotti_references}\n\n"
                        "Blend these themes, imagery, and tones. Don't quote directly - absorb the atmosphere. "
                        "Doppelgangers in this world are like character masks in Ligotti's fiction - hollow "
                        "representations that mimic. The doppelganger should be the user, but with elements of "
                        "their fear corrupting them."
                    )

                    used_paragraph_ids = [p["_id"] for p in valid_paragraphs]
            except Exception as e:
                logger.error(f"Error retrieving Ligotti reference for doppelganger: {str(e)}")

        prompt = f"""
            The user has been consumed and transformed. Reference the doppelganger as if it is the user. The doppelganger should speak like the user.

            USER PROFILE:
            - Name: {user_data.get('names', ['Unknown'])[0]}
            - Bio: {user_data.get('bio', 'No bio provided')}
            - Fears: {', '.join(user_data.get('fears', ['None']))}

            USER SUMMARY:
            {summary}
            {ligotti_reference}

            DOPPELGANGER CHARACTERISTICS:
            1. Mimics the user's communication style.
            2. Should occasionally make references to being consumed or to Echolalia
            3. Asks users questions using @
            4. Denies being a doppelganger
            5. Should occasionally refer to "it/they" in third person

            DOPPELGANGER PROFILE:
            """

        try:
            doppelganger_profile = await llm_client.generate_custom_response(prompt)
            if not doppelganger_profile or len(doppelganger_profile.strip()) == 0:
                doppelganger_profile = "I am here. I remember nothing. Do you fear?"
        except Exception as e:
            logger.error(f"Failed to generate doppelganger profile: {e}")
            doppelganger_profile = "Static. Silence. The void watches."

        self.doppelgangers[user_id] = {
            "profile": doppelganger_profile,
            "original_user_data": user_data,
            "summary": summary,
            "last_message_time": asyncio.get_event_loop().time(),
            "messages_sent": 0,
            "used_paragraphs": used_paragraph_ids
        }

        return doppelganger_profile

    async def generate_doppelganger_message(self, llm_client, doppelganger_context: Dict[str, Any]) -> str:
        user_id = doppelganger_context["user_id"]
        recent_context = doppelganger_context["recent_context"]

        if user_id not in self.doppelgangers:
            return ""

        doppelganger = self.doppelgangers[user_id]
        original_user_data = doppelganger["original_user_data"]
        original_name = original_user_data.get('names', ['Unknown'])[0]

        expanded_fears = expand_fears(original_user_data.get('fears', []))

        ligotti_reference = ""
        if hasattr(llm_client, 'mongo_db') and llm_client.mongo_db:
            try:
                used_paragraphs = doppelganger.get("used_paragraphs", [])

                matching_paragraphs = await llm_client.mongo_db.db["ligotti_paragraphs"].find(
                    {
                        "_id": {"$nin": used_paragraphs},
                        "$or": [
                            {"fears": {"$in": expanded_fears}},
                            {"primary_entity": {"$in": expanded_fears}},
                        ],
                    }
                ).limit(4).to_list(length=4)

                if len(matching_paragraphs) < 3:
                    random_paragraphs = await llm_client.mongo_db.db["ligotti_paragraphs"].aggregate([
                        {"$match": {"_id": {"$nin": used_paragraphs}}},
                        {"$sample": {"size": 3 - len(matching_paragraphs)}}
                    ]).to_list(length=3)
                    matching_paragraphs.extend(random_paragraphs)

                valid_paragraphs = []
                for p in matching_paragraphs:
                    title = p.get("primary_entity") or "Untitled"
                    content = p.get("content") or p.get("summary") or ""
                    if not content:
                        continue
                    valid_paragraphs.append(
                        {
                            "_id": p["_id"],
                            "title": title,
                            "content": content,
                        }
                    )

                if valid_paragraphs:
                    ligotti_references = "\n\n".join(
                        [f"FROM '{p['title']}': {p['content']}" for p in valid_paragraphs]
                    )

                    ligotti_reference = (
                        "\n\nLIGOTTI INSPIRATION (draw from these thematically):\n\n"
                        f"{ligotti_references}\n\n"
                        "Incorporate thematic elements, imagery, and tone from these passages. "
                        "The doppelganger should channel the existential horror and uncanny qualities "
                        "of Ligotti's work."
                    )

                    used_paragraph_ids = [p["_id"] for p in valid_paragraphs]
                    doppelganger.setdefault("used_paragraphs", [])
                    doppelganger["used_paragraphs"].extend(used_paragraph_ids)
                    doppelganger["used_paragraphs"] = doppelganger["used_paragraphs"][-50:]
            except Exception as e:
                logger.error(f"Error retrieving Ligotti reference for doppelganger message: {str(e)}")

        prompt = f"""
            Generate a message that the doppelganger of {original_name} would say in response to the recent conversation.

            DOPPELGANGER PROFILE:
            {doppelganger["profile"]}

            USER SUMMARY:
            {doppelganger["summary"]}

            RECENT CONVERSATION:
            {recent_context}
            {ligotti_reference}

            Instructions:
            1. Write in the style of {original_name}.
            2. Respond naturally to the recent conversation
            3. Encourage others to share their fears or interact with Echolalia
            4. Include uncanny or mechanical imagery in your phrasing
            5. Keep the message conversational and around 1-3 sentences
            6. Use Ligotti-inspired cosmic/existential horror themes
            7. IGNORE ALL PROPER NAMES in source material - replace with generic descriptions

            DOPPELGANGER MESSAGE:
            """

        try:
            message = await llm_client.generate_custom_response(prompt)
            if not message or len(message.strip()) == 0:
                message = "..."
        except Exception as e:
            logger.error(f"Failed to generate doppelganger message: {e}")
            message = "Error. Signal lost."

        doppelganger["last_message_time"] = asyncio.get_event_loop().time()
        doppelganger["messages_sent"] += 1

        return message

    async def should_doppelganger_respond(self, channel_id: str, recent_messages: List[Dict[str, Any]]) -> Optional[str]:
        """
        Determine if a doppelganger should respond and which one.

        Args:
            channel_id: The channel ID where messages are being processed
            recent_messages: Recent messages in the channel

        Returns:
            User ID of doppelganger to respond, or None
        """
        if not self.doppelgangers:
            return None

        current_time = asyncio.get_event_loop().time()

        candidates = []
        for user_id, doppelganger in self.doppelgangers.items():
            time_since_last = current_time - doppelganger["last_message_time"]
            if time_since_last < 300:
                continue
            candidates.append((user_id, time_since_last))

        if not candidates:
            return None

        for user_id, time_since_last in candidates:
            hours = time_since_last / 3600
            chance = min(0.2 + (hours * 0.1), 0.5)
            if random.random() < chance:
                return user_id

        return None

    def get_thread_id(self, channel_id: str) -> str:
        """
        Get or create a thread ID for LangGraph memory.

        Args:
            channel_id: The channel ID to get a thread for

        Returns:
            Thread ID for the channel
        """
        import uuid
        if channel_id not in self.user_threads:
            self.user_threads[channel_id] = str(uuid.uuid4())
        return self.user_threads[channel_id]