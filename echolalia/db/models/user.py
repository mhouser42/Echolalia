from typing import Dict, List, Any, Optional


class UserModel:
    """
    Model for user data storage and manipulation.
    """

    @staticmethod
    def create_default_user(user_id: str, display_name: str, remember_by_default: bool = True) -> Dict[str, Any]:
        """
        Create default user data structure

        Args:
            user_id: Discord user ID
            display_name: Display name to use as initial alias
            remember_by_default: Whether to remember users by default

        Returns:
            Default user data dictionary
        """
        return {
            "user_id": user_id,
            "aliases": [display_name],
            "names": [],
            "bio": "",
            "pronouns": {"subject": "it", "object": "it", "possessive": "its"},
            "fears": [],
            "hunger": 0.0,
            "consumed": False,
            "is_admin": False,
            "forget_on_shutdown": not remember_by_default
        }

    @staticmethod
    def sanitize_user_data(user_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Ensure user data has all required fields

        Args:
            user_data: User data to sanitize

        Returns:
            Sanitized user data with all required fields
        """
        result = user_data.copy()

        if "aliases" not in result:
            result["aliases"] = []

        if "names" not in result:
            result["names"] = []

        if "bio" not in result:
            result["bio"] = ""

        if "pronouns" not in result:
            result["pronouns"] = {"subject": "it", "object": "it", "possessive": "its"}

        if "fears" not in result:
            result["fears"] = []

        if "hunger" not in result:
            result["hunger"] = 0.0

        if "consumed" not in result:
            result["consumed"] = False

        if "is_admin" not in result:
            result["is_admin"] = False

        if "forget_on_shutdown" not in result:
            result["forget_on_shutdown"] = False

        return result

    @staticmethod
    def to_db_model(user_data: Dict[str, Any], user_id: str) -> Dict[str, Any]:
        """
        Convert user data to database model format

        Args:
            user_data: User data dictionary
            user_id: User ID to include in the model

        Returns:
            Database-ready user model
        """
        db_model = user_data.copy()
        db_model["user_id"] = user_id
        return db_model

    @staticmethod
    def from_db_model(db_model: Dict[str, Any]) -> Dict[str, Any]:
        """
        Convert database model to user data format

        Args:
            db_model: Database model dictionary

        Returns:
            User data dictionary
        """
        user_data = db_model.copy()
        if "user_id" in user_data:
            del user_data["user_id"]
        return user_data