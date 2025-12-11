from dataclasses import dataclass, field
from typing import Dict, List, Any, Optional
import json
from pathlib import Path
import logging

logger = logging.getLogger(__name__)


@dataclass
class LLMConfig:
    """LLM-specific configuration."""
    provider: str = ''
    model: str = ''
    api_url: Optional[str] = None
    proxy_key_name: Optional[str] = None
    max_tokens: int = 1024
    temperature: float = 0.7
    top_p: float = 0.99
    top_k: float = 0.25
    max_response_length: int = 1250
    base_system_prompt: str = "You narrate the words and actions of users in horror-inspired prose"
    additional_params: Dict[str, Any] = field(default_factory=dict)

    model_path: Optional[str] = None
    base_model_name: Optional[str] = None
    use_quantization: bool = True
    load_in_8bit: bool = True
    load_in_4bit: bool = False


@dataclass
class ImgConfig:
    provider: str = ""
    api_url: Optional[str] = None
    proxy_key_name: Optional[str] = None

    model: str = ""
    sd_model_checkpoint: str = ""
    width: int = 768
    height: int = 1024
    steps: int = 20
    cfg_scale: float = 7.0
    sampler_name: Optional[str] = None
    batch_size: int = 1

    base_img_prompt: str = ""
    additional_params: Dict[str, Any] = field(default_factory=dict)


@dataclass
class Config:
    """Structured configuration with type hints and validation."""
    mongo_connection: str
    fear_entities: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    log_level: str = 'INFO'

    llm: LLMConfig = field(default_factory=LLMConfig)

    use_img: bool = False
    img: Optional[ImgConfig] = None

    command_prefix: str = '!'
    channel_settings: Dict[str, str] = field(default_factory=dict)
    discord_rate_limit: float = 1.0
    api_rate_limit: float = 15.0
    typing_timeout: int = 10
    max_batch_wait: int = 30
    remember_users_by_default: bool = True

    bot_bio: str = ""
    use_langgraph: bool = True
    batch_timer: int = 2
    max_batch_timer: int = 5

    logging: Dict[str, str] = field(default_factory=dict)

    initial_channels: List[str] = field(default_factory=list)
    active_channels: List[str] = field(default_factory=list)

    detailed_help: Dict[str, str] = field(default_factory=dict)
    admin_help: Dict[str, str] = field(default_factory=dict)

    join_channel_message: str = ""
    send_startup_message: bool = True
    send_shutdown_message: bool = True
    startup_message: str = ""
    shutdown_message: str = ""
    about_text: str = ""

    hunger_rate: float = 0.1
    global_hunger: float = 0.0

    @classmethod
    def find_config_directory(cls) -> Path:
        """
        Find the config directory containing all config files.
        """
        current_dir = Path(__file__).resolve().parent
        while current_dir != current_dir.parent:
            config_dir = current_dir / 'resources' / 'data' / 'config'
            if config_dir.exists():
                return config_dir
            current_dir = current_dir.parent

        raise FileNotFoundError("Could not find config directory (resources/data/config/)")

    @classmethod
    def load_json_file(cls, filepath: Path) -> Dict[str, Any]:
        """
        Load JSON data from a file with error handling.
        """
        if not filepath.exists():
            raise FileNotFoundError(f"Configuration file not found: {filepath}")
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                return json.load(f)
        except json.JSONDecodeError as e:
            logger.error(f"Error decoding JSON from {filepath}: {e}")
            raise
        except Exception as e:
            logger.error(f"Error reading configuration file {filepath}: {e}")
            raise

    @classmethod
    def load_text_file(cls, filepath: Path) -> str:
        """
        Load raw text from a file, returning empty string if missing.
        """
        if not filepath.exists():
            return ""
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                return f.read()
        except Exception as e:
            logger.error(f"Error loading {filepath}: {e}")
            return ""

    @classmethod
    def from_json(cls, config_dir: Path = None):
        """
        Load configuration from multiple files.
        """
        if config_dir is None:
            config_dir = cls.find_config_directory()

        main_config_path = config_dir / 'config.json'
        main_data = cls.load_json_file(main_config_path)

        fear_entities_path = config_dir / 'fear_entities.json'
        fear_entities = cls.load_json_file(fear_entities_path)

        help_text_path = config_dir / 'help_text.json'
        help_text = cls.load_json_file(help_text_path)

        bot_texts_path = config_dir / 'bot_texts.json'
        bot_texts = cls.load_json_file(bot_texts_path)

        system_prompt_path = config_dir / 'system_prompt.txt'
        system_prompt = cls.load_text_file(system_prompt_path)

        img_prompt_path = config_dir / 'img_prompt.txt'
        img_prompt = cls.load_text_file(img_prompt_path)

        main_data['fear_entities'] = fear_entities
        main_data['detailed_help'] = help_text.get('detailed_help', {})
        main_data['admin_help'] = help_text.get('admin_help', {})

        main_data['join_channel_message'] = bot_texts.get('join_channel_message', "")
        main_data['startup_message'] = bot_texts.get('startup_message', "")
        main_data['shutdown_message'] = bot_texts.get('shutdown_message', "")
        main_data['about_text'] = bot_texts.get('about_text', "")

        if 'llm' in main_data:
            llm_data = main_data.pop('llm')
            if system_prompt:
                llm_data['base_system_prompt'] = system_prompt
            llm_config = LLMConfig(**llm_data)
        else:
            llm_config = LLMConfig()
            if system_prompt:
                llm_config.base_system_prompt = system_prompt

        img_config: Optional[ImgConfig] = None
        if 'img' in main_data:
            img_data = main_data.pop('img')
            if img_prompt:
                img_data['base_img_prompt'] = img_prompt
            img_config = ImgConfig(**img_data)

        loaded_files = []
        for file_path in [main_config_path, fear_entities_path, help_text_path, bot_texts_path, system_prompt_path, img_prompt_path]:
            if file_path.exists():
                loaded_files.append(file_path.name)

        logger.info(f"Loaded config from {len(loaded_files)} files: {', '.join(loaded_files)}")

        return cls(llm=llm_config, img=img_config, **main_data)


    @classmethod
    def get(cls, key: str, default=None):
        return getattr(cls, key, default)

    @classmethod
    def get_config(cls) -> 'Config':
        """
        Convenience method to get configuration, with fallback logging.
        """
        try:
            return cls.from_json()
        except FileNotFoundError:
            logger.error("Configuration files not found. Using minimal defaults.")
            return cls(
                mongo_connection="mongodb://localhost:27017/echolalia_db",
                fear_entities={},
                log_level='WARNING'
            )

    def get_llm_config_dict(self) -> Dict[str, Any]:
        """
        Convert LLM config to dictionary format expected by handlers.
        """
        llm_dict = {
            'provider': self.llm.provider,
            'model': self.llm.model,
            'max_tokens': self.llm.max_tokens,
            'temperature': self.llm.temperature,
            'top_p': self.llm.top_p,
            'max_response_length': self.llm.max_response_length,
            'base_system_prompt': self.llm.base_system_prompt,
            'additional_params': self.llm.additional_params,
            'fear_entities': self.fear_entities,
        }

        if self.llm.api_url:
            llm_dict['api_url'] = self.llm.api_url

        if self.llm.proxy_key_name:
            llm_dict['proxy_key_name'] = self.llm.proxy_key_name

        return llm_dict

    def update_global_hunger(self, new_hunger: float) -> None:
        """Update global hunger level."""
        self.global_hunger = new_hunger

    def get_channel_setting(self, channel_id: str) -> str:
        """Get setting for a specific channel."""
        return self.channel_settings.get(str(channel_id), "A mysterious, dimly lit room")

    def set_channel_setting(self, channel_id: str, setting: str) -> None:
        """Set setting for a specific channel."""
        self.channel_settings[str(channel_id)] = setting

    def save_to_files(self) -> None:
        """
        Save configuration back to JSON files.
        """
        try:
            config_dir = self.find_config_directory()

            main_config_path = config_dir / 'config.json'
            existing_config = self.load_json_file(main_config_path)

            existing_config['channel_settings'] = self.channel_settings
            existing_config['active_channels'] = self.active_channels
            existing_config['global_hunger'] = self.global_hunger

            existing_config['llm'] = {
                'provider': self.llm.provider,
                'model': self.llm.model,
                'api_url': self.llm.api_url,
                'proxy_key_name': self.llm.proxy_key_name,
                'max_tokens': self.llm.max_tokens,
                'temperature': self.llm.temperature,
                'top_p': self.llm.top_p,
                'max_response_length': self.llm.max_response_length,
                'additional_params': self.llm.additional_params
            }

            with open(main_config_path, 'w', encoding='utf-8') as f:
                json.dump(existing_config, f, indent=2)

            logger.info(f"Saved configuration to {main_config_path}")

        except Exception as e:
            logger.error(f"Error saving configuration: {str(e)}")
            raise

    def save(self) -> None:
        """
        Save configuration to JSON files.
        """
        try:
            config_dir = self.find_config_directory()

            main_config_path = config_dir / 'config.json'
            existing_config = self.load_json_file(main_config_path)

            existing_config['channel_settings'] = self.channel_settings
            existing_config['active_channels'] = self.active_channels
            existing_config['global_hunger'] = self.global_hunger

            existing_config['llm'] = {
                'provider': self.llm.provider,
                'model': self.llm.model,
                'api_url': self.llm.api_url,
                'proxy_key_name': self.llm.proxy_key_name,
                'max_tokens': self.llm.max_tokens,
                'temperature': self.llm.temperature,
                'top_p': self.llm.top_p,
                'max_response_length': self.llm.max_response_length,
                'additional_params': self.llm.additional_params
            }

            with open(main_config_path, 'w', encoding='utf-8') as f:
                json.dump(existing_config, f, indent=2)

            logger.info(f"Saved configuration to {main_config_path}")

        except Exception as e:
            logger.error(f"Error saving configuration: {str(e)}")
            raise

    def add_active_channel(self, channel_id: int) -> None:
        """Add a channel ID to active_channels if not already present."""
        if channel_id not in self.active_channels:
            self.active_channels.append(channel_id)

    def remove_active_channel(self, channel_id: int) -> None:
        """Remove a channel ID from active_channels."""
        self.active_channels = [
            cid for cid in self.active_channels
            if cid != channel_id
        ]

    def get_help_text(self, command_name: str, is_admin: bool = False) -> str:
        """
        Look up help text from detailed_help/admin_help.
        Admin help wins if present and is_admin=True.
        """
        if is_admin and command_name in self.admin_help:
            return self.admin_help[command_name]

        if command_name in self.detailed_help:
            return self.detailed_help[command_name]

        return f"No help available for '{command_name}'."