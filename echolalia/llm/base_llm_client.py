import aiohttp
import asyncio
from typing import Dict, Optional, Any, List
import logging
import json
import random
import time
import os
import re
from abc import ABC, abstractmethod

from echolalia.utils.config import LLMConfig
from echolalia.utils.fears import expand_fears

logger = logging.getLogger('LLMClient')


class BaseLLMClient(ABC):
    """
    Abstract base class for LLM API interactions and response generation.
    """

    def __init__(
        self,
        llm_config: "LLMConfig",
        fear_entities: Dict[str, Any],
        llm_token: Optional[str] = None,
        mongo_db: Optional[Any] = None
    ) -> None:
        """
        Initialize the BaseLLMClient for LLM API interactions.

        Args:
            llm_config: The LLM configuration object
            fear_entities: Dictionary of fear entities for context
            llm_token: Optional API token for the LLM service
            mongo_db: Optional MongoDB client for accessing user data
        """
        self.llm_config = llm_config
        self.fear_entities = fear_entities
        self.max_tokens: int = llm_config.max_tokens
        self.temperature: float = llm_config.temperature
        self.top_p: float = llm_config.top_p
        self.max_response_length: int = llm_config.max_response_length
        self.llm_token: Optional[str] = llm_token
        self._base_system_prompt: str = llm_config.base_system_prompt
        self.session: Optional[aiohttp.ClientSession] = None
        self.mongo_db = mongo_db

        logger.info(f"{self.__class__.__name__} initialized with model: {self.model}")

    @property
    def api_url(self) -> str:
        """API endpoint URL for the LLM service."""
        return self.llm_config.api_url

    @property
    def model(self) -> str:
        """Model name/identifier for the LLM service."""
        return self.llm_config.model

    @abstractmethod
    def _load_token(self) -> str:
        """Load the API token for the specific LLM service."""
        pass

    @abstractmethod
    def _format_messages(self, messages: List[Dict[str, str]]) -> Dict[str, Any]:
        """Format messages according to the specific LLM API requirements."""
        pass

    @abstractmethod
    def _extract_response_content(self, response_data: Dict[str, Any]) -> str:
        """Extract the content from the API response."""
        pass

    @abstractmethod
    def _get_headers(self) -> Dict[str, str]:
        """Get headers for API requests."""
        pass

    async def initialize(self) -> None:
        """
        Initialize the HTTP session and any provider-specific setup.
        Override in subclasses for provider-specific initialization.
        """
        if self.session is None:
            self.session = aiohttp.ClientSession()
            if not self.llm_token:
                self.llm_token = self._load_token()
            logger.info(f"Initialized {self.__class__.__name__}")

    async def cleanup(self) -> None:
        """
        Clean up the HTTP session and any provider-specific cleanup.
        Override in subclasses for provider-specific cleanup.
        """
        if self.session:
            await self.session.close()
            self.session = None
            logger.info(f"Cleaned up {self.__class__.__name__}")

    def get_entity_data(self, entity_name: str) -> Dict[str, Any]:
        """
        Get data for a specific fear entity.

        Args:
            entity_name: The name of the entity to get data for

        Returns:
            Entity data dictionary
        """
        return self.fear_entities.get(entity_name, {})

    async def get_entity_data_async(self, entity_name: str) -> Dict[str, Any]:
        """
        Get data for a specific fear entity from the database.

        Args:
            entity_name: The name of the entity to get data for

        Returns:
            Entity data dictionary
        """
        if self.mongo_db:
            try:
                entity_data = await self.mongo_db.get_fear_entity(entity_name)
                if entity_data:
                    return entity_data
            except Exception as e:
                logger.error(f"Error fetching entity data from database: {str(e)}")

        return self.fear_entities.get(entity_name, {})

    async def _make_api_call(self, messages: List[Dict[str, str]], temperature_offset: float = 0.0,
                             timeout: int = 300) -> str:
        request_data = self._format_messages(messages)
        request_data.update({
            'temperature': self.temperature + temperature_offset,
            'top_p': self.top_p,
            'max_tokens': self.max_tokens,
        })

        logger.debug(f"API REQUEST DATA: {json.dumps(request_data)}")

        headers = self._get_headers()

        if not self.session:
            raise RuntimeError("Session not initialized. Call initialize() first.")

        try:
            async with self.session.post(
                    self.api_url,
                    headers=headers,
                    json=request_data,
                    timeout=aiohttp.ClientTimeout(total=timeout)
            ) as response:
                if response.status == 200:
                    result: Dict[str, Any] = await response.json()
                    response_text: str = self._extract_response_content(result)
                    response_text = self._strip_think_content(response_text)
                    logger.debug(f"API RESPONSE: {response_text[:200]}...")

                    if "forbidden" in response_text.lower():
                        response_text = response_text.split("forbidden", 1)[0].strip()

                    return response_text
                else:
                    error_text = await response.text()
                    raise Exception(f"API Error {response.status}: {error_text[:200]}")
        except asyncio.TimeoutError:
            raise Exception("Request timed out")
        except Exception as e:
            logger.error(f"API call failed: {e}")
            raise

    async def generate_response(
        self,
        user_input: str,
        channel_id: str,
        narrative_context: Dict[str, Any],
        chat_history: Optional[List[Dict[str, Any]]] = None
    ) -> str:
        """
        Generate a response to a user message, injecting Ligotti summary plus random prose excerpts
        when appropriate to capture mood, style, and "puppetry" voice.
        """
        max_retries = 3
        active_user_data = self._get_active_user_data(narrative_context)
        should_use_ligotti = self._should_use_ligotti(narrative_context, active_user_data)
        ligotti_content = await self._get_ligotti_content(should_use_ligotti, active_user_data)

        for attempt in range(max_retries):
            try:
                result = await self._attempt_response_generation(
                    user_input, channel_id, narrative_context, chat_history,
                    ligotti_content, active_user_data, attempt
                )
                return self._truncate_response(result)
            except asyncio.TimeoutError:
                logger.warning(f"Timeout on attempt {attempt + 1}")
            except Exception as e:
                logger.error(f"Error on attempt {attempt + 1}: {e}", exc_info=True)

            if attempt < max_retries - 1:
                await asyncio.sleep(2 ** attempt)

        return "The ritual faltered, and the response could not be generated."

    def _get_active_user_data(self, narrative_context: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Get the active user data from narrative context."""
        active_users = narrative_context.get("active_users", {})
        if active_users:
            return next(iter(active_users.values()))
        return None

    def _should_use_ligotti(self, narrative_context: Dict[str, Any],
                           active_user_data: Optional[Dict[str, Any]]) -> bool:
        """Determine if Ligotti content should be used."""
        if narrative_context.get("global_hunger", 0.0) >= 4.0:
            return True

        if active_user_data:
            user_fears = expand_fears(active_user_data.get("fears", []))
            if "echolalia" in user_fears:
                return True

        return False

    async def _get_ligotti_content(self, should_use_ligotti: bool,
                                  active_user_data: Optional[Dict[str, Any]]) -> str:
        """Get Ligotti content if required."""
        if not should_use_ligotti or not self.mongo_db:
            return ""

        try:
            coll = self.mongo_db.db["ligotti_stories"]
            last_summary_doc = getattr(self, "_last_ligotti_summary_doc", None)
            story_title = last_summary_doc.get("title") if last_summary_doc else None

            if not story_title and active_user_data:
                story_title = active_user_data.get("last_story_title")

            story = await coll.find_one({"title": story_title}) or {}
            full_text = story.get("content", "")

            paragraphs = [p.strip() for p in re.split(r'\n\s*\n', full_text) if p.strip()]
            candidates = [p for p in paragraphs if 100 <= len(p.split()) <= 300]
            random_excerpts = random.sample(candidates, min(3, len(candidates)))

            summary = getattr(self, "_last_ligotti_summary", "")
            return (
                "LIGOTTI SUMMARY (for context):\n"
                f"{summary}\n\n"
                "LIGOTTI PROSE EXCERPTS:\n"
                + "\n\n---\n\n".join(random_excerpts)
                + "\n\nINSTRUCTIONS: Use the summary for plot context, then mirror the tone, pacing, "
                  "and imagery of the prose excerpts in your response. Refer to the user as puppet, "
                  "toy, pretty doll, or silly little thing. Vary which of these you use"
            )
        except Exception:
            logger.exception("Failed to build Ligotti context")
            return ""

    async def _attempt_response_generation(self, user_input: str, channel_id: str,
                                           narrative_context: Dict[str, Any],
                                           chat_history: Optional[List[Dict[str, Any]]],
                                           ligotti_content: str, active_user_data: Optional[Dict[str, Any]],
                                           attempt: int) -> str:
        """Attempt a single response generation."""
        str_cid = str(channel_id)
        system_prompt = await self._build_system_prompt(
            narrative_context, str_cid, ligotti_content, active_user_data, chat_history,
            user_input
        )

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_input}
        ]

        async def api_call():
            if attempt > 0:
                new_tok = self._load_token()
                if new_tok != self.llm_token:
                    self.llm_token = new_tok
            return await self._make_api_call(messages)

        queue = getattr(self, "message_queues", {}).get(str_cid)
        if queue:
            result = await queue.execute_api_task(api_call)
        else:
            result = await api_call()

        return result

    async def _build_system_prompt(self, narrative_context: Dict[str, Any], channel_id: str,
                                   ligotti_content: str, active_user_data: Optional[Dict[str, Any]],
                                   chat_history: Optional[List[Dict[str, Any]]], user_input: str) -> str:
        """Build the complete system prompt.

        Chat history is surfaced early so the model grounds its response in the most recent conversation.
        """
        setting = (
            narrative_context
            .get("channel_settings", {})
            .get(channel_id, "A mysterious, dimly lit room")
        )

        system_prompt = self._base_system_prompt.format(
            max_response_length=self.max_response_length,
            setting=setting
        )

        history_prompt = self._add_chat_history_prompt(chat_history)
        if history_prompt:
            system_prompt += (
                "\n\nThe following recent conversation in this channel is your primary context. "
                "Your response should stay consistent with it."
            )
            system_prompt += history_prompt

        system_prompt += "\nActive participants:"
        system_prompt += self._add_active_users_prompt(narrative_context)
        system_prompt += self._add_mentioned_users_prompt(narrative_context)
        system_prompt += await self._add_style_inspiration_prompt(
            active_user_data,
            ligotti_content
        )

        return (
            system_prompt
            + "\n\nUSER MESSAGE TO RESPOND TO: " + user_input
            + "\n\nCRITICAL INSTRUCTIONS:"
              "\n2. Acknowledge and directly respond to the user's message."
              "\n3. Describe fear entities via vivid imagery—no proper names."
              "\n4. Use puppetry voice as instructed above if in Ligotti mode."
        )


    def _add_active_users_prompt(self, narrative_context: Dict[str, Any]) -> str:
        """Add active users information to the prompt."""
        prompt = ""
        for uid, uinfo in narrative_context.get("active_users", {}).items():
            pr = uinfo["pronouns"]
            prompt += (
                f"\n- {uinfo['preferred_name']} "
                f"({pr['subject']}/{pr['object']}/{pr['possessive']})"
                + (f" - Fears: {', '.join(uinfo['fears'])}" if uinfo.get("fears") else "")
                + (f" - Bio: {uinfo['bio']}" if uinfo.get("bio") else "")
            )
        return prompt

    def _add_mentioned_users_prompt(self, narrative_context: Dict[str, Any]) -> str:
        """Add mentioned users information to the prompt."""
        prompt = ""
        if narrative_context.get("mentioned_users"):
            prompt += "\n\nMentioned users:"
            for uid, uinfo in narrative_context["mentioned_users"].items():
                pr = uinfo["pronouns"]
                prompt += (
                    f"\n- {uinfo['preferred_name']} "
                    f"({pr['subject']}/{pr['object']}/{pr['possessive']})"
                    + (f" - Fears: {', '.join(uinfo['fears'])}" if uinfo.get("fears") else "")
                    + (f" - Bio: {uinfo['bio']}" if uinfo.get("bio") else "")
                )
            prompt += (
                "\n\nIMPORTANT: When a user mentions another user, create interaction between them "
                "by weaving together their fears and bios."
            )
        return prompt

    async def _add_style_inspiration_prompt(self, active_user_data: Optional[Dict[str, Any]],
                                          ligotti_content: str) -> str:
        """Add style inspiration to the prompt from Ligotti or statements."""
        if ligotti_content:
            return "\n\n" + ligotti_content
        elif active_user_data and self.mongo_db:
            stmt = await self.find_matching_statement(active_user_data)
            if stmt:
                st_of = stmt.get("statement_of", "Unknown")
                st_text = stmt.get("statement", "")
                return (
                    "\n\nINSPIRATION FOR STYLE:\n"
                    f"Statement of {st_of}\n\n{st_text}\n\n"
                    "IMPORTANT: Mirror this prose style, themes, and settings."
                )
        return ""

    def _add_chat_history_prompt(self, chat_history: Optional[List[Dict[str, Any]]]) -> str:
        """Add chat history to the prompt."""
        if not chat_history:
            return ""

        prompt = "\n\nRecent conversation context:"
        for m in chat_history:
            prompt += f"\n{m.get('username', 'Unknown')}: {m.get('message', '')}"
        return prompt

    async def find_matching_statement(self, user_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Find a statement from the database that matches the user's fears, allowing partial matches.

        Args:
            user_data: The user's data dictionary containing fears

        Returns:
            A matching statement document or None if no matches found
        """
        if not self.mongo_db:
            logger.warning("MongoDB not available for statement matching")
            return None

        user_fears = expand_fears(user_data.get('fears', []))

        if not user_fears:
            logger.info("No fears found for user to match statements")
            return None

        try:
            matching_statements = await self._find_statements_by_fears(user_fears, user_data)

            if not matching_statements:
                logger.info(f"No statements found matching fears (even partially): {user_fears}")
                return None

            best_match = self._select_best_statements_match(matching_statements, user_fears)
            if best_match:
                logger.info(f"Found statement match for fears: {user_fears}")
                return best_match

            return None
        except Exception as e:
            logger.error(f"Error finding matching statement: {str(e)}", exc_info=True)
            return None

    async def _find_statements_by_fears(self, user_fears: List[str],
                                       user_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Find statements matching the user's fears."""
        exact_fear_query = {"fears": {"$in": user_fears}}
        matching_statements = await self.mongo_db.db.statements.find(exact_fear_query).to_list(None)

        if not matching_statements:
            logger.info(f"No exact statement matches for fears: {user_fears}, trying partial matches")

            all_statements = await self.mongo_db.db.statements.find({}).to_list(100)

            for statement in all_statements:
                statement_fears = statement.get('fears', [])

                for user_fear in user_fears:
                    if any(user_fear in sf or sf in user_fear for sf in statement_fears):
                        matching_statements.append(statement)
                        break

            if not matching_statements:
                user_entity = user_data.get('fear_entity', None)
                if user_entity:
                    entity_query = {"fear_entity": user_entity}
                    matching_statements = await self.mongo_db.db.statements.find(entity_query).to_list(None)

        return matching_statements

    def _select_best_statements_match(self, matching_statements: List[Dict[str, Any]],
                                    user_fears: List[str]) -> Optional[Dict[str, Any]]:
        """Select the best matching statement using scoring."""
        scored_matches = []

        for statement in matching_statements:
            statement_fears = statement.get('fears', [])
            exact_matches = len(set(user_fears).intersection(set(statement_fears)))

            partial_matches = 0
            for user_fear in user_fears:
                for statement_fear in statement_fears:
                    if user_fear == statement_fear:
                        continue
                    if user_fear in statement_fear or statement_fear in user_fear:
                        partial_matches += 1

            score = (exact_matches * 2) + partial_matches
            scored_matches.append((statement, score))

        if not scored_matches:
            return None

        scored_matches.sort(key=lambda x: x[1], reverse=True)
        max_score = scored_matches[0][1]
        best_matches = [item[0] for item in scored_matches if item[1] == max_score]

        return random.choice(best_matches)

    async def generate_event_response(self, context: Dict[str, Any],
                                     chat_history: Optional[List[Dict[str, Any]]] = None) -> str:
        """
        Generate a response for a narrative horror event based on the given context.

        Args:
            context: Context dictionary containing event details, entity info, user data, etc.
            chat_history: Optional chat history for additional context

        Returns:
            The generated event response text
        """
        return await self._retry_event_response_generation(context, chat_history, max_retries=3)

    async def _retry_event_response_generation(self, context: Dict[str, Any],
                                              chat_history: Optional[List[Dict[str, Any]]],
                                              max_retries: int) -> str:
        """Handle retry logic for event response generation."""
        for attempt in range(max_retries):
            try:
                return await self._attempt_event_response_generation(context, chat_history)
            except Exception as e:
                error_message = f"Error generating event response: {str(e)}"
                logger.error(error_message, exc_info=True)
                if attempt < max_retries - 1:
                    await asyncio.sleep(2 ** attempt)
                    continue
                return "They cannot feed. *They are hungry.*"
        return "They cannot feed. *They are hungry.*"

    async def _attempt_event_response_generation(self, context: Dict[str, Any],
                                               chat_history: Optional[List[Dict[str, Any]]]) -> str:
        """Attempt a single generation of event response."""
        event_prompt = await self._build_event_prompt(context, chat_history)

        logger.info(f"Generating event response for entity: {context['entity']}")
        logger.debug(f"FULL EVENT PROMPT:\n{event_prompt}")

        messages = [
            {"role": "system", "content": self._base_system_prompt},
            {"role": "user", "content": event_prompt}
        ]

        result = await self._make_api_call(messages, temperature_offset=0.2)
        logger.info("Event response generated: %s", result)
        return self._truncate_response(result)

    async def _build_event_prompt(self, context: Dict[str, Any],
                                 chat_history: Optional[List[Dict[str, Any]]]) -> str:
        """Build the complete event prompt."""
        event_prompt = "NARRATIVE HORROR EVENT\n\n"

        event_prompt += self._add_basic_event_details(context)
        event_prompt += self._add_target_details(context.get('user_data', {}))
        event_prompt += self._add_fear_instructions(context.get('user_data', {}))
        event_prompt += f"Global hunger level: {context['global_hunger']:.1f}\n\n"
        event_prompt += await self._add_style_inspiration_for_event(context.get('user_data', {}))
        event_prompt += self._add_chat_history(chat_history, context)
        event_prompt += "\nCRITICAL INSTRUCTION: Describe fear entities through their manifestations and effects. IGNORE ALL PROPER NAMES in source material.\n\n"
        event_prompt += self._add_event_type_instructions(context)
        event_prompt += "\nWrite a vivid, horrific description in 3rd person. Be specific. Focus on the target's unique fears and make it personal to them."

        return event_prompt

    def _add_basic_event_details(self, context: Dict[str, Any]) -> str:
        """Add basic event details to the prompt."""
        event_prompt = f"Current setting: {context['setting']}\n\n"
        event_prompt += f"Event type: {context['event_type']}\n"

        entity_data = context.get('entity_data') or {}
        event_prompt += f"Entity description: {entity_data.get('description', '')}\n"

        if 'creature_desc' in context and context['creature_desc']:
            event_prompt += f"\nExisting creature description: {context['creature_desc']}\n"

        return event_prompt

    def _add_target_details(self, user_data: Dict[str, Any]) -> str:
        """Add target details section to the prompt."""
        target_name = user_data['names'][0] if user_data.get('names') else user_data.get('aliases', ['Unknown'])[-1]

        event_prompt = "\nTARGET DETAILS:\n"
        event_prompt += f"- Name: {target_name}\n"
        event_prompt += f"- Bio: {user_data.get('bio', '')}\n"

        return event_prompt

    def _add_fear_instructions(self, user_data: Dict[str, Any]) -> str:
        """Add fear-related instructions to the prompt."""
        fears = user_data.get('fears', [])
        emphasized_fears = user_data.get('emphasized_fears', [])

        event_prompt = f"- All Fears: {', '.join(fears)}\n"

        if emphasized_fears:
            event_prompt += f"- PRIMARY FEARS TO EMPHASIZE: {', '.join(emphasized_fears)}\n"
            event_prompt += "IMPORTANT: Focus especially on these primary fears in your response!\n"
        elif fears:
            event_prompt += "IMPORTANT: Incorporate these fears into your response!\n"

        pronouns = user_data.get('pronouns', {'subject': 'they', 'object': 'them', 'possessive': 'their'})
        event_prompt += f"- Pronouns: {pronouns['subject']}/{pronouns['object']}/{pronouns['possessive']}\n\n"

        return event_prompt

    async def _add_style_inspiration_for_event(self, user_data: Dict[str, Any]) -> str:
        """Add style inspiration from Ligotti or matching statements."""
        should_use_ligotti = self._should_use_ligotti_for_event(user_data)

        if should_use_ligotti and self.mongo_db:
            ligotti_content = await self._get_ligotti_content_for_event(user_data)
            if ligotti_content:
                return "\n\n" + ligotti_content + "INSTRUCTIONS: Draw inspiration from the Ligotti excerpt above. Mirror its tone, themes, and imagery in your response.\n\n"

        if self.mongo_db and not should_use_ligotti:
            matching_statement = await self.find_matching_statement(user_data)
            if matching_statement:
                return self._format_statement_inspiration(matching_statement)

        return ""

    def _should_use_ligotti_for_event(self, user_data: Dict[str, Any]) -> bool:
        """Determine if Ligotti content should be used for this event."""
        user_fears = expand_fears(user_data.get('fears', []))

        if 'echolalia' in user_fears:
            logger.info("Using Ligotti content for event: User has 'echolalia' fear")
            return True

        global_hunger = user_data.get('global_hunger', 0.0)
        if global_hunger >= 4.0:
            logger.info(f"Using Ligotti content for event: Global hunger is {global_hunger} (≥ 4.0)")
            return True

        return False

    async def _get_ligotti_content_for_event(self, user_data: Dict[str, Any]) -> str:
        """Retrieve Ligotti content for event generation."""
        try:
            user_fears = expand_fears(user_data.get('fears', []))
            matching_stories = []

            if user_fears:
                matching_stories = await self.mongo_db.db["ligotti_stories"].find(
                    {"fears": {"$in": user_fears}}
                ).limit(3).to_list(length=3)

            if not matching_stories:
                random_stories = await self.mongo_db.db["ligotti_stories"].aggregate([
                    {"$sample": {"size": 1}}
                ]).to_list(length=1)
                if random_stories:
                    matching_stories = random_stories

            if matching_stories:
                story = matching_stories[0]
                story_title = story.get('title', 'Unknown')
                story_content = story.get('content', '')

                selected_paragraph = self._select_ligotti_paragraph(story_content)

                if selected_paragraph:
                    ligotti_content = f"INSPIRATION FROM LIGOTTI STORY '{story_title}':\n\n{selected_paragraph}\n\n"
                    logger.info(f"Including content from Ligotti story '{story_title}' for event")
                    return ligotti_content

        except Exception as e:
            logger.error(f"Error retrieving Ligotti content for event: {str(e)}", exc_info=True)

        return ""

    def _select_ligotti_paragraph(self, story_content: str) -> str:
        """Select an appropriate paragraph from Ligotti content."""
        paragraphs = re.split(r'\n\s*\n', story_content)
        selected_paragraph = ""

        for para in paragraphs:
            para = para.strip()
            word_count = len(para.split())
            if 50 <= word_count <= 200:
                selected_paragraph = para
                break

        if not selected_paragraph and paragraphs:
            long_para = max(paragraphs, key=lambda p: len(p.split()))
            words = long_para.split()
            if len(words) > 100:
                selected_paragraph = ' '.join(words[:100]) + "..."

        return selected_paragraph

    def _format_statement_inspiration(self, matching_statement: Dict[str, Any]) -> str:
        """Format matching statement as inspiration."""
        statement_text = matching_statement.get('statement', '')
        statement_of = matching_statement.get('statement_of', 'Unknown')

        event_prompt = "\nINSPIRATION FOR WRITING STYLE:\n"
        event_prompt += f"Statement of {statement_of}\n\n"

        max_statement_length = 20000
        if len(statement_text) > max_statement_length:
            statement_text = statement_text[:max_statement_length] + "..."

        event_prompt += f"Statement excerpt: {statement_text}\n\n"
        event_prompt += "IMPORTANT: Draw inspiration from this statement's prose style, themes, entities, and settings. Adapt these elements to the target's specific fears and situation. IGNORE ALL PROPER NAMES mentioned in the statement - these are irrelevant to your response.\n\n"

        return event_prompt

    def _add_chat_history(self, chat_history: Optional[List[Dict[str, Any]]],
                         context: Dict[str, Any]) -> str:
        """Add relevant chat history to the prompt."""
        if not chat_history:
            return ""

        event_prompt = "\nRecent interactions with the target:"
        user_messages = [msg for msg in chat_history if msg.get("user_id") == context.get("user_id")]

        for msg in user_messages[-5:]:
            message = msg.get("message", "")
            event_prompt += f"\n- {message}"

        return event_prompt

    def _add_event_type_instructions(self, context: Dict[str, Any]) -> str:
        """Add instructions specific to the event type."""
        event_type = context['event_type']

        instructions = {
            'creature_creation': "INSTRUCTIONS: Describe the emergence suitable for the setting of a creature that is inspired by the users biography and fears. Focus on the physical description and emergence. \n",
            'feeding_start': "INSTRUCTIONS: Describe the first appearance of the horror entity. Clearly describe what appears and how it relates to the target's fears.\n",
            'feeding_attempt': "INSTRUCTIONS: Describe it directly confronting the target. Show both the entity's actions and the target's reactions. Make it clear the entity is targeting them specifically because of their fears.\n",
            'feeding_success': "INSTRUCTIONS: Describe the successful consumption or transformation of the target.\n",
            'feeding_fail': "INSTRUCTIONS: Describe how the target manages to escape or resist.",
            'regurgitation': "INSTRUCTIONS: Describe the target's return after being consumed.",
            'doppelganger_reveal': "INSTRUCTIONS: Describe a doppelganger of the target appearing after their consumption. Treat the doppelganger as if they are the user. Hint at connections to Echolalia.\n"
        }

        return instructions.get(event_type, "")

    async def generate_custom_response(self, prompt: str, temperature_offset: float = 0.0) -> str:
        """
        Generate a custom response with the given prompt.

        Args:
            prompt: The custom prompt to send to the LLM
            temperature_offset: Optional adjustment to temperature for creativity

        Returns:
            The generated response
        """
        max_retries = 3

        for attempt in range(max_retries):
            try:
                logger.debug(f"CUSTOM PROMPT:\n{prompt}")

                messages = [
                    {"role": "system", "content": self._base_system_prompt},
                    {"role": "user", "content": prompt}
                ]

                result = await self._make_api_call(messages, temperature_offset, timeout=300)
                return self._truncate_response(result)

            except asyncio.TimeoutError:
                logger.warning(f"Timeout on custom response attempt {attempt + 1}")
            except Exception as e:
                logger.error(f"Error on custom response attempt {attempt + 1}: {str(e)}", exc_info=True)

            if attempt < max_retries - 1:
                await asyncio.sleep(2 ** attempt)

        return "The gears in the strange contraption's skull grind painfully. They cannot speak."

    def _truncate_response(self, text: str) -> str:
        """
        Truncate a response to a safe length for Discord.

        Args:
            text: The text to truncate

        Returns:
            Truncated text that ends at a natural break point
        """
        discord_safe_length: int = 1500
        if len(text) <= discord_safe_length:
            return text

        truncated = text[:discord_safe_length]
        end_pos = self._find_truncation_point(truncated, discord_safe_length)

        result = text[:end_pos + 1]
        if text.startswith('*') and not result.endswith('*'):
            result += '*'
        return result

    def _find_truncation_point(self, truncated: str, safe_length: int) -> int:
        """Find the best point to truncate text."""
        last_period = truncated.rfind('.')
        last_exclamation = truncated.rfind('!')
        last_question = truncated.rfind('?')

        break_candidates = [p for p in [last_period, last_exclamation, last_question]
                           if p > safe_length * 0.75]

        if break_candidates:
            return max(break_candidates)

        last_sentence_break = max(last_period, last_exclamation, last_question)
        if last_sentence_break > 0:
            return last_sentence_break

        last_space = truncated.rfind(' ')
        return last_space if last_space > 0 else safe_length - 3

    def _strip_think_content(self, text: str) -> str:
        if not text:
            return text

        start = text.find("<think>")
        end = text.find("</think>")

        if start != -1 and end != -1 and end > start:
            before = text[:start]
            after = text[end + len("</think>"):]
            combined = (before + after).strip()
            if combined:
                return combined

        text = re.sub(r"\*?<think>\*?", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\*?</think>\*?", "", text, flags=re.IGNORECASE)
        return text.strip()